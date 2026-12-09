import sqlite3

from fastapi.testclient import TestClient

from app import db
from app.config import settings
from app.main import app
from .test_api import make_case


DETAILS = {
    "name": "Jordan Lee", "email": "Jordan@Example.com", "soccer_level": "Amateur / club",
    "use_case": "Post-game review as a referee", "role": "", "team": "", "bio": "",
    "password": "matchday-test",
}


def test_signup_returning_email_signin_and_edit_keep_history():
    with TestClient(app) as c:
        created = c.post("/api/profiles", json=DETAILS)
        assert created.status_code == 200
        profile = created.json()
        assert profile["email"] == "jordan@example.com" and not profile["is_guest"]
        assert profile["has_password"]
        assert "password_hash" not in created.text and DETAILS["password"] not in created.text
        cid = make_case(c, "review", profile["id"])
        signed_in = c.post("/api/profiles/login", json={"email": " JORDAN@example.com ", "password": DETAILS["password"]})
        assert signed_in.json()["id"] == profile["id"]
        updated = c.put(f"/api/profiles/{profile['id']}", json={
            **DETAILS, "name": "Jordan", "email": "new@example.com", "role": "Referee",
            "bio": "Working toward my first season.",
            "password": "",
        })
        assert updated.status_code == 200
        assert updated.json()["bio"] == "Working toward my first season."
        assert c.get(f"/api/profiles/{profile['id']}").json()["name"] == "Jordan"
        assert c.post("/api/profiles/login", json={"email": "new@example.com", "password": DETAILS["password"]}).json()["id"] == profile["id"]
        assert [case["id"] for case in c.get("/api/cases", params={"profile_id": profile["id"]}).json()] == [cid]


def test_email_lookup_messages_and_duplicates():
    with TestClient(app) as c:
        assert c.post("/api/profiles/login", json={"email": "nobody@example.com", "password": "test"}).status_code == 404
        original = c.post("/api/profiles", json=DETAILS).json()
        assert c.post("/api/profiles", json={**DETAILS, "email": "jordan@EXAMPLE.com"}).status_code == 409
        other = c.post("/api/profiles", json={**DETAILS, "email": "other@example.com"}).json()
        assert c.put(f"/api/profiles/{other['id']}", json=DETAILS).status_code == 409
        assert c.get(f"/api/profiles/{original['id']}").json()["email"] == "jordan@example.com"


def test_guests_can_review_and_train_and_have_separate_histories():
    with TestClient(app) as c:
        account = c.post("/api/profiles", json=DETAILS).json()
        guest = c.post("/api/profiles/guest").json()
        another_guest = c.post("/api/profiles/guest").json()
        assert guest["is_guest"] and another_guest["id"] != guest["id"]
        guest_review = make_case(c, "review", guest["id"])
        guest_training = make_case(c, "training", guest["id"])
        account_review = make_case(c, "review", account["id"])
        guest_history = c.get("/api/cases", params={"profile_id": guest["id"]}).json()
        account_history = c.get("/api/cases", params={"profile_id": account["id"]}).json()
        assert {case["id"] for case in guest_history} == {guest_review, guest_training}
        assert {case["id"] for case in account_history} == {account_review}
        assert c.get("/api/cases", params={"profile_id": another_guest["id"]}).json() == []


def test_existing_database_migrates_without_losing_profiles_or_cases():
    settings.data_dir.mkdir(parents=True)
    with sqlite3.connect(settings.db_path) as conn:
        conn.executescript(db.SCHEMA)
        conn.execute("INSERT INTO profiles (id, name, created_at) VALUES ('old', 'Sam', '2026-12-01')")
    db.create_case(case_id="old-case", mode="training", description="Existing clip", video_paths=[], profile_id="old")
    db.init_db()
    db.init_db()  # Migration also works on subsequent starts.
    assert db.get_profile("old")["name"] == "Sam"
    assert db.get_profile("old")["email"] == ""
    assert not db.get_profile("old")["has_password"]
    updated = db.update_profile("old", **{**DETAILS, "email": "sam@example.com"})
    assert updated["id"] == "old"
    assert db.get_profile_by_email("sam@example.com")["id"] == "old"
    assert db.list_cases(profile_id="old")[0]["id"] == "old-case"


def test_password_is_required_for_accounts_and_checked_at_login():
    with TestClient(app) as c:
        assert c.post("/api/profiles", json={**DETAILS, "password": ""}).status_code == 400
        profile = c.post("/api/profiles", json=DETAILS).json()
        assert c.post("/api/profiles/login", json={"email": DETAILS["email"]}).status_code == 422
        wrong = c.post("/api/profiles/login", json={"email": DETAILS["email"], "password": "wrong"})
        assert wrong.status_code == 401 and "Incorrect password" in wrong.json()["detail"]
        assert c.post("/api/profiles/login", json={"email": DETAILS["email"], "password": DETAILS["password"].upper()}).status_code == 401
        with db.connect() as conn:
            stored = conn.execute("SELECT password_hash FROM profiles WHERE id = ?", (profile["id"],)).fetchone()[0]
        assert stored and stored != DETAILS["password"]


def test_password_change_preserves_profile_and_invalidates_old_password():
    with TestClient(app) as c:
        profile = c.post("/api/profiles", json=DETAILS).json()
        updated = c.put(f"/api/profiles/{profile['id']}", json={**DETAILS, "password": "a different password"})
        assert updated.status_code == 200 and updated.json()["id"] == profile["id"]
        assert "password_hash" not in updated.text and "a different password" not in updated.text
        assert c.post("/api/profiles/login", json={"email": DETAILS["email"], "password": DETAILS["password"]}).status_code == 401
        signed_in = c.post("/api/profiles/login", json={"email": DETAILS["email"], "password": "a different password"})
        assert signed_in.json()["id"] == profile["id"]


def test_existing_email_only_account_can_add_password_and_keep_history():
    with TestClient(app) as c:
        old = db.create_profile(**{**DETAILS, "email": DETAILS["email"].lower(), "password": ""})
        cid = make_case(c, "review", old["id"])
        assert c.post("/api/profiles/login", json={"email": DETAILS["email"], "password": "new"}).status_code == 409
        updated = c.put(f"/api/profiles/{old['id']}", json=DETAILS)
        assert updated.json()["has_password"]
        assert c.post("/api/profiles/login", json={"email": DETAILS["email"], "password": DETAILS["password"]}).json()["id"] == old["id"]
        assert c.get("/api/cases", params={"profile_id": old["id"]}).json()[0]["id"] == cid
