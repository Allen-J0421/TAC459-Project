"""Multi-view upload contract and joint analysis; no real model calls or dataset files."""
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import db
from app.config import Settings, settings
from app.main import app
from app.pipeline import runner
from .test_api import FAKE_VIDEO, FakeGemini, make_profile


def upload(c, count=3, *, mode="review", profile_id=None, clips=None):
    data = {"mode": mode, "description": "Different views of the same challenge"}
    if profile_id:
        data["profile_id"] = profile_id
    files = clips if clips is not None else [
        (f"clip_{i}.mp4", FAKE_VIDEO[1] + bytes([i]), "video/mp4") for i in range(count)
    ]
    return c.post("/api/cases", data=data, files=[("video", f) for f in files])


def assert_no_uploads():
    assert db.list_cases() == []
    assert list(settings.uploads_dir.iterdir()) == []


@pytest.mark.parametrize("mode", ["review", "training"])
def test_all_four_views_form_one_case_and_one_joint_analysis(mode, monkeypatch):
    fake = FakeGemini()
    monkeypatch.setattr(settings, "mock_gemini", False)
    monkeypatch.setattr(runner, "get_client", lambda: fake)
    with TestClient(app) as c:
        pid = make_profile(c) if mode == "training" else None
        r = upload(c, 4, mode=mode, profile_id=pid)
        assert r.status_code == 201, r.text
        cid = r.json()["id"]
        stored = db.get_case(cid)
        assert stored["status"] == "done"
        assert len(db.list_cases()) == 1
        assert [Path(p).name for p in stored["video_paths"]] == [f"view{i}.mp4" for i in range(4)]
        assert fake.uploaded == stored["video_paths"]
        assert fake.deleted == [f"file:{p}" for p in fake.uploaded]
        assert [call[0] for call in fake.calls] == ["perception", "reasoning"]
        contents = fake.calls[0][2]
        for i, path in enumerate(stored["video_paths"]):
            assert contents[2 * i:2 * i + 2] == [f"Camera view {i}:", f"file:{path}"]
            video = c.get(f"/api/cases/{cid}/video/{i}", headers={"Range": "bytes=0-99"})
            assert video.status_code == 206
            assert video.content == (FAKE_VIDEO[1] + bytes([i]))[:100]
        assert "Number of views: 4" in contents[-1]
        case = c.get(f"/api/cases/{cid}", params={"profile_id": pid} if pid else {}).json()
        assert case["views"] == 4
        if mode == "review":
            assert case["revealed"] and "decision" in case
        else:
            assert not case["revealed"]
            assert not {"decision", "graph", "perception", "usage", "expert_label", "rule_snippets", "attempt"} & case.keys()


def test_multiview_training_reveals_only_after_this_profiles_attempt():
    with TestClient(app) as c:
        pid, other = make_profile(c), make_profile(c, "Other")
        r = upload(c, mode="training", profile_id=pid)
        cid = r.json()["id"]
        for view in range(3):
            assert c.get(f"/api/cases/{cid}/video/{view}").status_code == 200
        assert not c.get(f"/api/cases/{cid}", params={"profile_id": pid}).json()["revealed"]
        assert "decision" not in c.get("/api/cases", params={"profile_id": pid}).json()[0]
        attempt = c.post(f"/api/cases/{cid}/attempts", json={
            "profile_id": pid, "severity": "Offence + Yellow Card", "action_type": "Tackle",
            "rationale": "Late challenge visible from multiple camera angles.",
        })
        assert attempt.status_code == 201, attempt.text
        shown = attempt.json()
        assert shown["views"] == 3 and shown["revealed"] and shown["attempt"]["feedback"]
        assert not c.get(f"/api/cases/{cid}", params={"profile_id": other}).json()["revealed"]
        assert c.get(f"/api/profiles/{pid}/stats").json()["attempts"] == 1


@pytest.mark.parametrize("max_views,count,status", [(4, 4, 201), (4, 5, 400), (2, 2, 201), (2, 3, 400)])
def test_configured_count_limit_is_published_and_enforced(max_views, count, status, monkeypatch):
    monkeypatch.setattr(settings, "max_views", max_views)
    with TestClient(app) as c:
        assert c.get("/api/health").json()["max_views"] == max_views
        assert upload(c, count).status_code == status
        if status != 201:
            assert_no_uploads()


@pytest.mark.parametrize("clips,status", [
    ([], 422),
    ([("empty.mp4", b"", "video/mp4")], 400),
    ([FAKE_VIDEO, ("notes.txt", b"not video", "text/plain")], 415),
    ([FAKE_VIDEO, ("empty.mp4", b"", "video/mp4")], 400),
])
def test_invalid_uploads_leave_no_case_or_partial_files(clips, status):
    with TestClient(app) as c:
        assert upload(c, clips=clips).status_code == status
        assert_no_uploads()


def test_single_and_combined_size_limits_and_exact_boundary(monkeypatch):
    monkeypatch.setattr(settings, "max_upload_mb", 1)
    monkeypatch.setattr(settings, "max_total_upload_mb", 2)
    one_mb = ("one.mp4", b"0" * (1024 * 1024), "video/mp4")
    too_big = ("big.mp4", one_mb[1] + b"0", "video/mp4")
    with TestClient(app) as c:
        h = c.get("/api/health").json()
        assert h["max_upload_mb"] == 1 and h["max_total_upload_mb"] == 2
        r = upload(c, clips=[FAKE_VIDEO, too_big])
        assert r.status_code == 413 and "View 2" in r.json()["detail"]
        assert_no_uploads()
        r = upload(c, clips=[one_mb, one_mb, FAKE_VIDEO])
        assert r.status_code == 413 and "together" in r.json()["detail"]
        assert_no_uploads()
        assert upload(c, clips=[one_mb, one_mb]).status_code == 201


@pytest.mark.parametrize("failure", ["write", "database"])
def test_save_failure_cleans_preceding_views(failure, monkeypatch):
    with TestClient(app, raise_server_exceptions=False) as c:
        if failure == "write":
            original = Path.open
            def fail_second_view(path, *args, **kwargs):
                if path.name == "view1.mp4" and args and args[0] == "wb":
                    raise OSError("Simulated disk failure")
                return original(path, *args, **kwargs)
            monkeypatch.setattr(Path, "open", fail_second_view)
        else:
            def fail_database(**kwargs):
                raise RuntimeError("Simulated database failure")
            monkeypatch.setattr(db, "create_case", fail_database)
        assert upload(c).status_code == 500
        assert_no_uploads()


def test_multiview_training_still_requires_valid_profile():
    with TestClient(app) as c:
        for pid in (None, "does-not-exist"):
            assert upload(c, mode="training", profile_id=pid).status_code == 400
        assert_no_uploads()


def test_partial_model_upload_failure_is_not_success_and_retry_keeps_all_views(monkeypatch):
    class FailSecondUpload(FakeGemini):
        def upload_video(self, path):
            if self.uploaded:
                raise RuntimeError("Second view upload failed")
            return super().upload_video(path)

    failed = FailSecondUpload()
    monkeypatch.setattr(settings, "mock_gemini", False)
    monkeypatch.setattr(runner, "get_client", lambda: failed)
    with TestClient(app) as c:
        cid = upload(c).json()["id"]
        case = c.get(f"/api/cases/{cid}").json()
        assert case["status"] == "error" and case["views"] == 3
        assert "Second view upload failed" in case["error"] and "decision" not in case
        assert not failed.calls  # no partial perception or reasoning
        assert failed.deleted == [f"file:{failed.uploaded[0]}"]
        good = FakeGemini()
        monkeypatch.setattr(runner, "get_client", lambda: good)
        monkeypatch.setattr(settings, "max_views", 1)  # config changes must not truncate existing cases
        assert c.post(f"/api/cases/{cid}/retry").status_code == 200
        assert c.get(f"/api/cases/{cid}").json()["status"] == "done"
        assert good.uploaded == db.get_case(cid)["video_paths"] and len(good.uploaded) == 3


def test_default_limits_and_invalid_configuration(monkeypatch):
    for name in ("MAX_VIEWS", "MAX_UPLOAD_MB", "MAX_TOTAL_UPLOAD_MB"):
        monkeypatch.delenv(name, raising=False)
    configured = Settings()
    assert (configured.max_views, configured.max_upload_mb, configured.max_total_upload_mb) == (4, 50, 100)
    monkeypatch.setenv("MAX_VIEWS", "2")
    assert Settings().max_views == 2
    monkeypatch.setenv("MAX_TOTAL_UPLOAD_MB", "0")
    with pytest.raises(ValueError, match="MAX_TOTAL_UPLOAD_MB"):
        Settings()
