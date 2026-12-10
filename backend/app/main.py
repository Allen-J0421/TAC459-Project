"""RefAI API + static web app.

Run locally:  uvicorn app.main:app --reload   (from backend/)
"""
from __future__ import annotations

import logging
import shutil
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from . import db, samples
from .config import settings
from .pipeline import runner, training
from .rules_loader import load_rulebook
from .schemas import ActionIn, AttemptIn, ProfileIn, ProfileLoginIn, SampleCaseIn

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("refai")

VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".webm", ".mkv", ".avi"}


@asynccontextmanager
async def lifespan(_: FastAPI):
    db.init_db()
    settings.uploads_dir.mkdir(parents=True, exist_ok=True)
    yield


app = FastAPI(title="RefAI", version="0.1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["*"], allow_headers=["*"])


# ---------------------------------------------------------------- helpers

def _rule_snippets(case: dict, book) -> dict:
    ids = set(case["decision"].get("cited_rules", []))
    ids |= {n["rule_id"] for n in case["graph"]["nodes"] if n.get("rule_id")}
    return {rid: {"title": book.title_for(rid) or rid, "text": book.text_for(rid)} for rid in sorted(ids)}


def present_case(case: dict, profile_id: str | None, *, full: bool = True) -> dict:
    """Training cases are withheld until this profile has submitted an attempt."""
    attempt = db.get_attempt(case["id"], profile_id) if case["mode"] == "training" else None
    revealed = case["mode"] == "review" or attempt is not None
    perception = case.get("perception") or {}
    out = {
        "id": case["id"], "mode": case["mode"], "source": case["source"], "status": case["status"],
        "stage": case["stage"], "description": case["description"], "views": len(case["video_paths"]),
        "created_at": case["created_at"], "error": case["error"], "revealed": revealed,
        "referee_action": case["referee_action"], "rules_grounded": bool(case["rules_grounded"]),
        "incident_timestamp_s": perception.get("incident_timestamp_s"),
        "has_expert_label": case.get("expert_label") is not None,
    }
    if case.get("sample_id"):
        template = samples.find(case["sample_id"])
        out.update(sample_id=case["sample_id"], sample_title=template["title"] if template else "Sample incident")
    if not (revealed and case["status"] == "done"):
        return out
    if not full:
        out["decision"] = {k: case["decision"][k] for k in ("severity", "action_type", "confidence")}
        return out
    book = load_rulebook(settings.rules_dir)
    out.update(perception=perception, decision=case["decision"], graph=case["graph"],
               rule_snippets=_rule_snippets(case, book), usage=case["usage"], expert_label=case.get("expert_label"))
    if attempt:
        out["attempt"] = {k: attempt[k] for k in ("id", "answer", "rationale", "verdict", "feedback", "created_at")}
    return out


def _get_case_or_404(case_id: str) -> dict:
    case = db.get_case(case_id)
    if case is None:
        raise HTTPException(404, "Case not found")
    return case


def _check_sample_owner(case: dict, profile_id: str | None) -> None:
    # Reuse the prototype's profile identity contract; do not expose another
    # user's sample attempt/results just because the underlying clips are public.
    if case.get("sample_id") and (not profile_id or profile_id != case["profile_id"]):
        raise HTTPException(403, "This sample run belongs to another profile")


# ---------------------------------------------------------------- health, profiles

@app.get("/api/health")
def health():
    book = load_rulebook(settings.rules_dir)
    return {"ok": True, "mock": settings.mock_gemini, "model": "mock" if settings.mock_gemini else settings.gemini_model,
            "api_key_set": bool(settings.gemini_api_key), "rules_grounded": book.grounded, "laws": sorted(book.laws),
            "max_views": settings.max_views, "max_upload_mb": settings.max_upload_mb,
            "max_total_upload_mb": settings.max_total_upload_mb}


@app.post("/api/profiles")
def create_profile(body: ProfileIn):
    details = body.model_dump()
    details["name"] = body.name.strip()
    details["email"] = body.email.strip().lower()
    if details["email"] and db.get_profile_by_email(details["email"]):
        raise HTTPException(409, "An account with this email already exists. Sign in instead.")
    if details["email"] and not body.password:
        raise HTTPException(400, "Choose a password to create your account.")
    return db.create_profile(**details)


@app.post("/api/profiles/login")
def login_profile(body: ProfileLoginIn):
    profile = db.get_profile_by_email(body.email.strip().lower())
    if profile is None:
        raise HTTPException(404, "No account with this email yet. Create an account to get started.")
    if not profile["has_password"]:
        raise HTTPException(409, "This profile needs a password. Set one from Your profile on the device where you created it.")
    if not db.check_profile_password(profile["id"], body.password):
        raise HTTPException(401, "Incorrect password. Try again.")
    return profile


@app.post("/api/profiles/guest")
def create_guest_profile():
    return db.create_profile("Guest", is_guest=True)


@app.put("/api/profiles/{profile_id}")
def update_profile(profile_id: str, body: ProfileIn):
    if db.get_profile(profile_id) is None:
        raise HTTPException(404, "Profile not found")
    details = body.model_dump()
    details["name"] = body.name.strip()
    details["email"] = body.email.strip().lower()
    existing = db.get_profile_by_email(details["email"]) if details["email"] else None
    if existing and existing["id"] != profile_id:
        raise HTTPException(409, "This email belongs to another account.")
    return db.update_profile(profile_id, **details)


@app.get("/api/profiles/{profile_id}")
def get_profile(profile_id: str):
    p = db.get_profile(profile_id)
    if p is None:
        raise HTTPException(404, "Profile not found")
    return p


@app.get("/api/profiles/{profile_id}/stats")
def get_profile_stats(profile_id: str):
    if db.get_profile(profile_id) is None:
        raise HTTPException(404, "Profile not found")
    return training.profile_stats(profile_id)


# ---------------------------------------------------------------- cases

@app.get("/api/samples")
def list_samples():
    return samples.catalog()


@app.get("/api/samples/{sample_id}/video/{view}")
def sample_video(sample_id: str, view: int):
    sample = samples.find(sample_id)
    if sample is None:
        raise HTTPException(404, "Sample not found")
    if not 0 <= view < len(sample["clips"]):
        raise HTTPException(404, "No such view")
    reason = samples.unavailable_reason(sample, enforce_limit=False)
    if reason:
        raise HTTPException(503, reason)
    return FileResponse(samples.paths(sample)[view], media_type="video/mp4")


@app.post("/api/samples/{sample_id}/cases", status_code=201)
def start_sample(sample_id: str, body: SampleCaseIn, background: BackgroundTasks):
    sample = samples.find(sample_id)
    if sample is None:
        raise HTTPException(404, "Sample not found")
    if db.get_profile(body.profile_id) is None:
        raise HTTPException(400, "Choose a valid account or guest profile first")
    reason = samples.unavailable_reason(sample)
    if reason:
        raise HTTPException(400 if len(sample["clips"]) > settings.max_views else 503, reason)
    case, created = db.create_sample_case(
        sample_id=sample_id, mode=body.mode, profile_id=body.profile_id, request_id=str(body.request_id),
        description=sample["title"], video_paths=samples.paths(sample),
    )
    if case["sample_id"] != sample_id or case["mode"] != body.mode:
        raise HTTPException(409, "This request was already used for another sample or mode")
    if created:
        background.add_task(runner.run_pipeline, case["id"])
    return {"id": case["id"]}

@app.post("/api/cases", status_code=201)
def create_case(background: BackgroundTasks, video: list[UploadFile] = File(...), description: str = Form(""),
                mode: str = Form("review"), profile_id: str | None = Form(None)):
    if mode not in {"review", "training"}:
        raise HTTPException(400, "mode must be 'review' or 'training'")
    if mode == "training" and (not profile_id or db.get_profile(profile_id) is None):
        raise HTTPException(400, "Training mode needs a valid profile_id")
    # Repeated `video` fields accept multiple views; a legacy single field still works.
    if not video or len(video) > settings.max_views:
        raise HTTPException(400, f"Upload 1–{settings.max_views} camera views of the same incident")
    for i, clip in enumerate(video):
        ext = Path(clip.filename or "").suffix.lower()
        if not ((clip.content_type or "").startswith("video/") or ext in VIDEO_EXTS):
            raise HTTPException(415, f"View {i + 1}: please upload a video file (mp4, mov, webm)")
    if len(description) > 500:
        raise HTTPException(400, "Description is limited to 500 characters")

    case_id = db.new_id()
    folder = settings.uploads_dir / case_id
    folder.mkdir(parents=True, exist_ok=True)
    limit = settings.max_upload_mb * 1024 * 1024
    total_limit = settings.max_total_upload_mb * 1024 * 1024
    total = 0
    paths = []
    try:
        for i, clip in enumerate(video):
            ext = Path(clip.filename or "").suffix.lower()
            dest = folder / f"view{i}{ext if ext in VIDEO_EXTS else '.mp4'}"
            written = 0
            with dest.open("wb") as fh:
                while chunk := clip.file.read(1024 * 1024):
                    written += len(chunk)
                    total += len(chunk)
                    if written > limit:
                        raise HTTPException(413, f"View {i + 1} is larger than {settings.max_upload_mb} MB")
                    if total > total_limit:
                        raise HTTPException(413, f"Videos together exceed {settings.max_total_upload_mb} MB")
                    fh.write(chunk)
            if not written:
                raise HTTPException(400, f"View {i + 1} is empty")
            paths.append(str(dest))
        db.create_case(case_id=case_id, mode=mode, description=description, video_paths=paths,
                       profile_id=profile_id)
    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    background.add_task(runner.run_pipeline, case_id)
    return {"id": case_id}


@app.get("/api/cases")
def list_cases(mode: str | None = None, profile_id: str | None = None):
    return [present_case(c, profile_id, full=False) for c in db.list_cases(mode=mode, profile_id=profile_id)
            if profile_id or not c.get("sample_id")]


@app.get("/api/cases/{case_id}")
def get_case(case_id: str, profile_id: str | None = None):
    case = _get_case_or_404(case_id)
    _check_sample_owner(case, profile_id)
    return present_case(case, profile_id)


@app.get("/api/cases/{case_id}/video/{view}")
def get_video(case_id: str, view: int, profile_id: str | None = None):
    case = _get_case_or_404(case_id)
    _check_sample_owner(case, profile_id)
    if not 0 <= view < len(case["video_paths"]):
        raise HTTPException(404, "No such view")
    path = Path(case["video_paths"][view])
    if not path.is_file():
        raise HTTPException(404, "Video file missing")
    return FileResponse(path)  # supports HTTP Range requests (seeking on mobile Safari)


@app.post("/api/cases/{case_id}/action")
def set_action(case_id: str, body: ActionIn, profile_id: str | None = None):
    case = _get_case_or_404(case_id)
    _check_sample_owner(case, profile_id)
    if case["mode"] != "review" or case["status"] != "done":
        raise HTTPException(400, "Only finished review cases take a referee action")
    db.update_case(case_id, referee_action=body.action)
    return {"id": case_id, "referee_action": body.action}


@app.post("/api/cases/{case_id}/retry")
def retry_case(case_id: str, background: BackgroundTasks, profile_id: str | None = None):
    case = _get_case_or_404(case_id)
    _check_sample_owner(case, profile_id)
    if not db.queue_retry(case_id):
        raise HTTPException(400, "Only failed cases can be retried")
    background.add_task(runner.run_pipeline, case_id)
    return {"id": case_id}


@app.post("/api/cases/{case_id}/attempts", status_code=201)
def submit_attempt(case_id: str, body: AttemptIn):
    case = _get_case_or_404(case_id)
    _check_sample_owner(case, body.profile_id)
    if case["mode"] != "training":
        raise HTTPException(400, "Attempts are only for training cases")
    if case["status"] != "done":
        raise HTTPException(409, "RefAI is still analysing this clip")
    if db.get_profile(body.profile_id) is None:
        raise HTTPException(404, "Profile not found")
    if db.get_attempt(case_id, body.profile_id):
        raise HTTPException(409, "You already submitted a decision for this clip")

    answer = {"severity": body.severity.value, "action_type": body.action_type.value, "restart": body.restart.value}
    verdict = training.score_verdict(answer, case["decision"], case.get("expert_label"))
    history = training.history_summary(body.profile_id)
    try:
        feedback, usage = training.run_feedback(runner.get_client(), case, answer, body.rationale, verdict, history)
    except Exception as exc:
        log.exception("feedback failed for case %s", case_id)
        raise HTTPException(502, f"Could not generate feedback: {exc}") from exc
    db.create_attempt(case_id=case_id, profile_id=body.profile_id, answer=answer, rationale=body.rationale,
                      verdict=verdict, feedback=feedback.model_dump(mode="json"))
    db.update_case(case_id, usage=(case["usage"] or []) + [usage])
    return present_case(db.get_case(case_id), body.profile_id)  # type: ignore[arg-type]


# ---------------------------------------------------------------- rules

@app.get("/api/rules")
def list_rules():
    book = load_rulebook(settings.rules_dir)
    return {"grounded": book.grounded,
            "laws": [{"id": law.id, "title": law.title,
                      "sections": [{"id": s.id, "title": s.title} for s in law.sections]}
                     for law in sorted(book.laws.values(), key=lambda l: int(l.id[1:]))]}


@app.get("/api/rules/{law_id}")
def get_rule(law_id: str):
    law = load_rulebook(settings.rules_dir).laws.get(law_id)
    if law is None:
        raise HTTPException(404, "Law not loaded")
    return {"id": law.id, "title": law.title, "intro": law.intro, "markdown": law.markdown,
            "sections": [{"id": s.id, "title": s.title, "text": s.text} for s in law.sections]}


# ---------------------------------------------------------------- web app (built React files)

@app.get("/{path:path}", include_in_schema=False)
def spa(path: str):
    if path.startswith("api/"):
        return JSONResponse({"detail": "Not Found"}, status_code=404)
    dist = settings.frontend_dist
    index = dist / "index.html"
    if not index.is_file():
        return JSONResponse({"detail": "Frontend not built. Run `npm run build` in frontend/ or use the Vite dev server."},
                            status_code=404)
    candidate = (dist / path).resolve()
    if path and candidate.is_file() and dist.resolve() in candidate.parents:
        return FileResponse(candidate)
    return FileResponse(index)
