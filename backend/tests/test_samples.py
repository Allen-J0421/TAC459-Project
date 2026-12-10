"""Public templates, independent personal runs and reproducible assets (no model calls)."""
import copy
import hashlib
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app import db, sample_assets, samples
from app.config import settings
from app.main import app
from app.pipeline import runner
from .test_api import FakeGemini, make_profile


@pytest.fixture
def library(tmp_path, monkeypatch):
    manifest = copy.deepcopy(sample_assets.MANIFEST)
    source = tmp_path / "source"
    for sample in manifest["cases"]:
        for clip in sample["clips"]:
            data = b"\x00\x00\x00\x18ftypmp42" + clip["path"].encode()
            clip.update(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
            path = source / clip["path"]
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
    monkeypatch.setattr(sample_assets, "MANIFEST", manifest)
    monkeypatch.setattr(samples, "MANIFEST", manifest)
    monkeypatch.setattr(settings, "samples_dir", tmp_path / "installed")
    assert sample_assets.install(settings.samples_dir, source) == (14, 0)
    return source


def start(c, pid, mode="review", sample="action_0", key=None):
    return c.post(f"/api/samples/{sample}/cases", json={"profile_id": pid, "mode": mode, "request_id": str(key or uuid4())})


def test_catalog_and_preview_never_start_ai(library, monkeypatch):
    def forbidden(*args):
        raise AssertionError("Preview must not invoke AI")
    monkeypatch.setattr(runner, "run_pipeline", forbidden)
    with TestClient(app) as c:
        catalog = c.get("/api/samples").json()
        assert len(catalog["samples"]) == 5 and all(s["available"] for s in catalog["samples"])
        assert [s["views"] for s in catalog["samples"]] == [3, 3, 3, 2, 3]
        assert [Path(p).name for p in samples.paths(samples.find("action_4"))] == ["clip_0.mp4", "clip_1.mp4", "clip_3.mp4"]
        for sample in catalog["samples"]:
            for view in range(sample["views"]):
                video = c.get(f"/api/samples/{sample['id']}/video/{view}", headers={"Range": "bytes=0-11"})
                assert video.status_code == 206 and len(video.content) == 12
        assert not db.list_cases()
        assert not any(word in json.dumps(catalog) for word in ["severity", "expert_label", "annotations.json", "Yellow Card", "video_paths"])
        assert c.get("/api/samples/action_0/annotations.json").status_code == 404


@pytest.mark.parametrize("mode", ["review", "training"])
def test_all_views_in_one_analysis_and_idempotent_start(library, monkeypatch, mode):
    fake = FakeGemini()
    monkeypatch.setattr(runner, "get_client", lambda: fake)
    with TestClient(app) as c:
        pid, key = make_profile(c), uuid4()
        result = start(c, pid, mode, key=key)
        assert result.status_code == 201, result.text
        cid = result.json()["id"]
        assert start(c, pid, mode, key=key).json()["id"] == cid
        assert len(db.list_cases()) == 1
        saved = db.get_case(cid)
        assert saved["sample_id"] == "action_0" and saved["source"] == "mvfoul" and saved["status"] == "done"
        assert saved["expert_label"] is None
        assert fake.uploaded == samples.paths(samples.find("action_0"))
        assert [call[0] for call in fake.calls] == ["perception", "reasoning"]
        assert fake.deleted == [f"file:{p}" for p in fake.uploaded]
        shown = c.get(f"/api/cases/{cid}", params={"profile_id": pid}).json()
        assert shown["views"] == 3 and shown["sample_title"] == "Sample incident 01"
        assert shown["revealed"] == (mode == "review")
        if mode == "training":
            assert not {"decision", "graph", "perception", "expert_label", "rule_snippets", "usage"} & shown.keys()
        assert start(c, pid, "training" if mode == "review" else "review", key=key).status_code == 409
        assert start(c, pid, mode, sample="action_1", key=key).status_code == 409


def test_users_and_guests_have_independent_answers_history_and_actions(library):
    with TestClient(app) as c:
        a, b = make_profile(c), c.post("/api/profiles/guest").json()["id"]
        key = uuid4()
        ca, cb = start(c, a, "training", key=key).json()["id"], start(c, b, "training", key=key).json()["id"]
        assert ca != cb and db.get_case(ca)["video_paths"] == db.get_case(cb)["video_paths"]
        body = {"profile_id": a, "severity": "Offence + No Card", "action_type": "Tackle", "rationale": "The defender makes contact after the ball has gone."}
        answered = c.post(f"/api/cases/{ca}/attempts", json=body)
        assert answered.status_code == 201 and answered.json()["revealed"] and answered.json()["attempt"]["feedback"]
        assert not c.get(f"/api/cases/{cb}", params={"profile_id": b}).json()["revealed"]
        assert c.get(f"/api/profiles/{a}/stats").json()["attempts"] == 1
        assert c.get(f"/api/profiles/{b}/stats").json()["attempts"] == 0
        for owner, cid in [(a, ca), (b, cb)]:
            assert [s["id"] for s in c.get("/api/cases", params={"profile_id": owner}).json()] == [cid]
        assert c.get("/api/cases").json() == []
        for params in ({}, {"profile_id": a}):
            assert c.get(f"/api/cases/{cb}", params=params).status_code == 403
            assert c.get(f"/api/cases/{cb}/video/0", params=params).status_code == 403
            assert c.post(f"/api/cases/{cb}/retry", params=params).status_code == 403
            assert c.post(f"/api/cases/{cb}/action", params=params, json={"action": "accept"}).status_code == 403
        assert c.post(f"/api/cases/{cb}/attempts", json=body).status_code == 403
        review = start(c, a).json()["id"]
        assert c.post(f"/api/cases/{review}/action", params={"profile_id": b}, json={"action": "accept"}).status_code == 403
        assert c.post(f"/api/cases/{review}/action", params={"profile_id": a}, json={"action": "accept"}).status_code == 200
        assert db.get_case(cb)["referee_action"] is None


def test_missing_corrupt_and_over_limit_samples(library, monkeypatch):
    with TestClient(app) as c:
        pid = make_profile(c)
        path = settings.samples_dir / "action_0/clip_0.mp4"
        path.write_bytes(b"broken")
        listing = c.get("/api/samples").json()["samples"][0]
        assert not listing["available"] and "damaged" in listing["unavailable_reason"]
        assert start(c, pid).status_code == 503
        assert c.get("/api/samples/action_0/video/0").status_code == 503
        path.unlink()
        assert start(c, pid).status_code == 503
        assert sample_assets.install(settings.samples_dir, library) == (1, 13)
        monkeypatch.setattr(settings, "max_views", 2)
        assert start(c, pid).status_code == 400
        assert not c.get("/api/samples").json()["samples"][0]["available"]
        assert start(c, pid, sample="action_3").status_code == 201
        assert len(db.list_cases()) == 1


def test_invalid_requests(library):
    with TestClient(app) as c:
        pid = make_profile(c)
        assert start(c, pid, sample="not-found").status_code == 404
        assert start(c, "not-a-user").status_code == 400
        assert start(c, pid, mode="other").status_code == 422
        assert c.post("/api/samples/action_0/cases", json={"profile_id": pid, "mode": "review", "request_id": "bad"}).status_code == 422
        for index in (-1, 3):
            assert c.get(f"/api/samples/action_0/video/{index}").status_code == 404
        assert c.get("/api/samples/not-found/video/0").status_code == 404
        assert not db.list_cases()


def test_installer_idempotency_and_checksum_rejection(library):
    assert sample_assets.install(settings.samples_dir, library) == (0, 14)
    assert len(list(settings.samples_dir.rglob("*.mp4"))) == 14
    assert not list(settings.samples_dir.rglob("*.json"))
    (library / "action_0/clip_0.mp4").write_bytes(b"tampered")
    destination = library.parent / "rejected"
    with pytest.raises(ValueError, match="checksum"):
        sample_assets.install(destination, library)
    assert not list(destination.rglob("*.mp4"))


def test_migration_and_restart_preserve_old_and_new_data(library):
    settings.data_dir.mkdir(parents=True)
    with sqlite3.connect(settings.db_path) as conn:
        conn.executescript(db.SCHEMA)
        conn.execute("INSERT INTO profiles (id,name,created_at) VALUES ('old','Old profile','2026-01-01')")
    db.create_case(case_id="old-case", mode="review", description="Existing", video_paths=["old.mp4"], profile_id="old")
    with TestClient(app) as c:
        cid = start(c, "old").json()["id"]
    db.init_db()
    with TestClient(app) as c:
        assert c.get(f"/api/cases/{cid}", params={"profile_id": "old"}).json()["status"] == "done"
        assert c.get(f"/api/cases/{cid}/video/2", params={"profile_id": "old"}).status_code == 200
        assert db.get_case("old-case")["video_paths"] == ["old.mp4"]
        assert db.get_profile("old")["name"] == "Old profile"
        assert len(db.list_cases(profile_id="old")) == 2
        assert sample_assets.install(settings.samples_dir, library) == (0, 14)


def test_atomic_concurrent_idempotency(library):
    db.init_db()
    pid = db.create_profile("Concurrent")["id"]
    kwargs = dict(sample_id="action_0", mode="review", profile_id=pid, request_id=str(uuid4()),
                  description="Sample incident 01", video_paths=samples.paths(samples.find("action_0")))
    with ThreadPoolExecutor(max_workers=4) as executor:
        results = list(executor.map(lambda _: db.create_sample_case(**kwargs), range(8)))
    assert sum(created for case, created in results) == 1
    assert len({case["id"] for case, created in results}) == 1


def test_failed_analysis_can_retry_all_shared_views(library, monkeypatch):
    class Broken(FakeGemini):
        def upload_video(self, path):
            if self.uploaded:
                raise RuntimeError("Second view failed")
            return super().upload_video(path)
    broken = Broken()
    monkeypatch.setattr(runner, "get_client", lambda: broken)
    with TestClient(app) as c:
        pid = make_profile(c)
        cid = start(c, pid).json()["id"]
        assert db.get_case(cid)["status"] == "error"
        assert not broken.calls and len(broken.deleted) == 1
        good = FakeGemini()
        monkeypatch.setattr(runner, "get_client", lambda: good)
        assert c.post(f"/api/cases/{cid}/retry", params={"profile_id": pid}).status_code == 200
        assert db.get_case(cid)["status"] == "done"
        assert good.uploaded == samples.paths(samples.find("action_0"))
        assert c.post(f"/api/cases/{cid}/retry", params={"profile_id": pid}).status_code == 400
