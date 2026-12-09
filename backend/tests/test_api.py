import json

from fastapi.testclient import TestClient

from app.config import settings
from app.main import app
from app.pipeline import mock, runner

FAKE_VIDEO = ("clip.mp4", b"\x00\x00\x00\x18ftypmp42" + b"0" * 4096, "video/mp4")


def client():
    return TestClient(app)


def make_profile(c, name="Sam"):
    r = c.post("/api/profiles", json={"name": name})
    assert r.status_code == 200
    return r.json()["id"]


def make_case(c, mode, profile_id=None):
    data = {"mode": mode, "description": "Defender slides in"}
    if profile_id:
        data["profile_id"] = profile_id
    r = c.post("/api/cases", data=data, files={"video": FAKE_VIDEO})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_review_flow_reveals_decision_and_graph():
    with client() as c:
        cid = make_case(c, "review")
        case = c.get(f"/api/cases/{cid}").json()
        assert case["status"] == "done" and case["revealed"]
        assert case["decision"]["severity"] == "Offence + No Card"
        assert case["decision"]["cited_rules"] == ["L12.1"]  # only IDs from the loaded fixture Law
        assert case["rule_snippets"]["L12.1"]["text"].startswith("A direct free kick")
        assert {n["type"] for n in case["graph"]["nodes"]} == {"evidence", "rule", "inference", "decision"}
        assert c.post(f"/api/cases/{cid}/action", json={"action": "accept"}).json()["referee_action"] == "accept"
        assert c.post(f"/api/cases/{cid}/action", json={"action": "nope"}).status_code == 422


def test_training_withholds_until_attempt_then_reveals_with_feedback():
    with client() as c:
        pid = make_profile(c)
        cid = make_case(c, "training", pid)
        hidden = c.get(f"/api/cases/{cid}", params={"profile_id": pid}).json()
        assert hidden["status"] == "done" and not hidden["revealed"]
        assert hidden["incident_timestamp_s"] == 4.0
        blob = json.dumps(hidden)
        for leak in ("decision", "graph", "perception", "explanation", "Offence + No Card", "rule_snippets"):
            assert leak not in blob, leak
        listed = json.dumps(c.get("/api/cases", params={"profile_id": pid}).json())
        assert "Offence + No Card" not in listed

        body = {"profile_id": pid, "severity": "Offence + Yellow Card", "action_type": "Tackle",
                "rationale": "Late sliding tackle on the ankle after the ball was gone."}
        r = c.post(f"/api/cases/{cid}/attempts", json=body)
        assert r.status_code == 201, r.text
        shown = r.json()
        assert shown["revealed"] and shown["decision"]["severity"] == "Offence + No Card"
        assert shown["attempt"]["verdict"]["vs_ai"]["points"] == 70
        fb = shown["attempt"]["feedback"]
        graph_ids = {n["id"] for n in shown["graph"]["nodes"]}
        assert set(fb["addressed_node_ids"]) <= graph_ids
        assert c.post(f"/api/cases/{cid}/attempts", json=body).status_code == 409

        # another profile still sees it hidden
        other = make_profile(c, "Alex")
        assert not c.get(f"/api/cases/{cid}", params={"profile_id": other}).json()["revealed"]

        stats = c.get(f"/api/profiles/{pid}/stats").json()
        assert stats["attempts"] == 1 and stats["common_confusions"][0]["you_said"] == "Offence + Yellow Card"


def test_training_requires_profile_and_rejects_non_video():
    with client() as c:
        r = c.post("/api/cases", data={"mode": "training"}, files={"video": FAKE_VIDEO})
        assert r.status_code == 400
        r = c.post("/api/cases", data={"mode": "review"}, files={"video": ("notes.txt", b"hi", "text/plain")})
        assert r.status_code == 415


def test_video_supports_range_requests():
    with client() as c:
        cid = make_case(c, "review")
        r = c.get(f"/api/cases/{cid}/video/0", headers={"Range": "bytes=0-99"})
        assert r.status_code == 206 and len(r.content) == 100
        assert c.get(f"/api/cases/{cid}/video/3").status_code == 404


def test_rules_endpoints_and_health():
    with client() as c:
        rules = c.get("/api/rules").json()
        assert rules["grounded"] and rules["laws"][0]["id"] == "L12"
        assert c.get("/api/rules/L12").json()["sections"][1]["id"] == "L12.3"
        assert c.get("/api/rules/L1").status_code == 404
        h = c.get("/api/health").json()
        assert h["mock"] and h["laws"] == ["L12"]


class FakeGemini:
    """Stands in for GeminiClient to exercise the real (non-mock) code path without a key."""

    def __init__(self):
        self.calls, self.uploaded, self.deleted = [], [], []

    def upload_video(self, path):
        self.uploaded.append(path)
        return f"file:{path}"

    def delete_file(self, f):
        self.deleted.append(f)

    def generate(self, *, call, contents, out, system, temperature=None):
        self.calls.append((call, out.__name__, contents))
        if call == "perception":
            return mock.perception(1), mock.usage(call)
        if call == "reasoning":
            from app.rules_loader import load_rulebook
            return mock.reasoning(mock.perception(1), load_rulebook(settings.rules_dir)), mock.usage(call)
        raise AssertionError(call)


def test_real_client_path(monkeypatch):
    fake = FakeGemini()
    monkeypatch.setattr(settings, "mock_gemini", False)
    monkeypatch.setattr(runner, "get_client", lambda: fake)
    with client() as c:
        cid = make_case(c, "review")
        case = c.get(f"/api/cases/{cid}").json()
    assert case["status"] == "done", case.get("error")
    assert [x[:2] for x in fake.calls] == [("perception", "PerceptionOut"), ("reasoning", "ReasoningOut")]
    assert fake.deleted == [f"file:{p}" for p in fake.uploaded]  # uploaded videos cleaned up
    reasoning_input = fake.calls[1][2][0]
    assert "[L12.1] Direct free kick" in reasoning_input and "OBSERVATIONS" in reasoning_input


def test_pipeline_error_is_reported(monkeypatch):
    monkeypatch.setattr(settings, "mock_gemini", False)
    monkeypatch.setattr(settings, "gemini_api_key", "")
    with client() as c:
        cid = make_case(c, "review")
        case = c.get(f"/api/cases/{cid}").json()
    assert case["status"] == "error" and "GEMINI_API_KEY" in case["error"]


def test_history_only_lists_cases_associated_with_the_profile():
    with client() as c:
        pid = make_profile(c)
        other = make_profile(c, "Alex")
        review = make_case(c, "review", pid)
        unowned = make_case(c, "review")
        other_review = make_case(c, "review", other)
        mine = make_case(c, "training", pid)
        theirs = make_case(c, "training", other)
        ids = [x["id"] for x in c.get("/api/cases", params={"profile_id": pid}).json()]
    assert set(ids) == {review, mine}
    assert unowned not in ids and other_review not in ids and theirs not in ids
