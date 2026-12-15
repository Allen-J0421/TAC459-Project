# RefAI — Rule-Grounded Review, Referee Training & Reasoning Graph

**Product summary:** RefAI gives amateur and college soccer referees affordable, explainable video review.
Google Gemini analyzes multiple camera angles, recommends a ruling grounded in the official Laws of the Game,
and shows its reasoning as an interactive graph. Training mode coaches referees on their calls. The referee
always decides.

TAC 459 AI Capstone · Fall 2026 · Team 3 (BrainTrust)

**Team:** Allen Jiang, Daniel Soufer, Xingyun Mou, Astrid Dong, Nicholas Luu, Tommy Shu, Ryuichi Niwa

| | Link |
|---|---|
| Live website (desktop and mobile) | [tac459-project-production.up.railway.app](https://tac459-project-production.up.railway.app) |
| Final video recording | [Google Drive](https://drive.google.com/file/d/1qRPhSKsJ-FWE0z7EEenNJPbNIZ6zxnNg/view?usp=sharing) |
| Final presentation (PDF) | [Google Drive](https://drive.google.com/file/d/1V6vhVFMaCUd8n3J76gcz3L0HMfqXXtwx/view?usp=sharing) |
| Revised product roadmap (PDF) | [Google Drive](https://drive.google.com/file/d/1Fnp3ZeLv4un8SnYmXqn7-jwyzQ6y1_7m/view?usp=sharing) · [copy in this repo](docs/roadmap/RefAI-Final-Product-Roadmap.pdf) · [summary below](#5-final-product-roadmap) |
| Original shared MVP | [RefAI-MVP-TAC459](https://github.com/Allen-J0421/RefAI-MVP-TAC459) · [section below](#3-original-shared-mvp) |
| Prototypes 1–3 | [Prototype 1](https://drive.google.com/drive/folders/1nxTSOEfOZ8A3oGduTDjSgOcmf9U7L2_M?usp=sharing) · [Prototype 2](https://drive.google.com/drive/folders/1im8cMjzYXFzfG_qPf4U6r0Avw7xcznqj?usp=sharing) · [Prototype 3](https://drive.google.com/drive/folders/14sy1uc_zEmsmDYfiUAp409yO3ix9SJyb?usp=drive_link) · [section below](#4-three-small-group-prototypes) |

**Contents:** [1. Final product](#1-final-product) ·
[2. Technical documentation](#2-technical-documentation) ·
[3. Original shared MVP](#3-original-shared-mvp) ·
[4. Three small-group prototypes](#4-three-small-group-prototypes) ·
[5. Final product roadmap](#5-final-product-roadmap)

# 1. Final product

RefAI helps soccer referees review disputed plays:
upload one or more views of the same incident, and RefAI recommends a ruling with an explanation, the Laws it relies on, and an
interactive **reasoning graph** (Evidence → Rule → Inference → Decision). The referee keeps the final call.

**Referee Training mode:** RefAI analyses the uploaded views together but keeps its decision hidden on the server. The trainee
watches, submits a ruling + rationale, then gets a You-vs-RefAI comparison, personalised coaching
(based on their history), and the reasoning graph with what they covered / missed highlighted.

**Core features**

- Multi-angle incident analysis (upload up to 3 views on the live site, or pick one of five sample incidents)
- AI-generated foul and card recommendations with validated rule citations
- Interactive reasoning graph and an `Inconclusive` / "Review recommended" warning for weak footage
- Personalised referee training: judge clips blind, then compare with RefAI and get coaching
- Human-controlled final decisions: accept, ask for more review, or reject every recommendation
- Accounts, guest access, case history and a Laws of the Game library

## Try it on your phone

Scan the code with your phone camera, or open
**[tac459-project-production.up.railway.app](https://tac459-project-production.up.railway.app)**.

<a href="https://tac459-project-production.up.railway.app"><img src="docs/refai-qr.png" alt="QR code that opens the RefAI website" width="240"></a>

RefAI is a mobile-friendly website, so there is nothing to install. Choose **Explore as a guest**, then open
**Review Incident** or **Training** and pick a sample case. You don't need your own video.

## Desktop screenshots

| | |
|---|---|
| <img src="docs/screenshots/desktop-1-review-upload.jpg" alt="Review Incident page with the multi-view upload area" width="440"><br>**Review a disputed play:** upload one or more camera views of the same incident. | <img src="docs/screenshots/desktop-2-sample-cases.jpg" alt="Sample case picker with five sample incidents" width="440"><br>**Sample cases:** try one of five public multi-angle incidents with no upload. |
| <img src="docs/screenshots/desktop-3-case-result.jpg" alt="Case result with video player, RefAI recommendation and Your Call buttons" width="440"><br>**RefAI recommendation:** the ruling, confidence and decision report; the referee accepts, asks for more review or rejects. | <img src="docs/screenshots/desktop-5-reasoning-graph.jpg" alt="Reasoning graph linking evidence and Laws to an inference and a decision" width="440"><br>**Reasoning graph:** timestamped evidence and cited Laws lead to the inference and the decision. |
| <img src="docs/screenshots/desktop-4-rules-library.jpg" alt="Rules Library showing Law 11 Offside" width="440"><br>**Rules Library:** the IFAB Laws 11, 12 and 14 that RefAI is allowed to cite. | |

## Mobile screenshots

| | | | | |
|---|---|---|---|---|
| <img src="docs/screenshots/mobile-1-welcome.jpg" alt="Mobile welcome page" width="160"> | <img src="docs/screenshots/mobile-2-review-upload.jpg" alt="Mobile Review Incident upload" width="160"> | <img src="docs/screenshots/mobile-3-training.jpg" alt="Mobile Training page" width="160"> | <img src="docs/screenshots/mobile-4-training-samples.jpg" alt="Mobile training sample case picker" width="160"> | <img src="docs/screenshots/mobile-5-rules-library.jpg" alt="Mobile Rules Library" width="160"> |
| Welcome: get started or explore as a guest | Review a disputed play | Training: judge clips blind | Training with a sample incident | Laws of the Game library |

# 2. Technical documentation

The sections below cover AI integration, architecture, technologies, setup and execution, frontend and
backend, database, API, evaluation and deployment.

## How it works

```
React (Vite) mobile-first web app ──/api──▶ FastAPI
                                            ├─ 1 Perception  Gemini + video → timestamped, verdict-free observations
                                            ├─ 2 Rules       rules/laws/*.md (no RAG) pasted into the prompt with IDs
                                            ├─ 3 Reasoning   Gemini (text) → decision + reasoning graph (JSON schema)
                                            ├─ 4 Graph check networkx: DAG repair, layout, citation guard
                                            ├─ 5 Training    Gemini (text) → coaching feedback vs. RefAI's analysis
                                            └─ SQLite        profiles, cases, attempts
```

- **Frontier model:** Google Gemini (`GEMINI_MODEL`, default `gemini-3.8-flash`) via `google-genai`,
  with JSON-schema-constrained output. Only call 1 sends video; calls 2–3 are small text calls.
  Token usage per call is logged and shown on each result page.
- **Class concept used:** knowledge graphs with `networkx` (Class 7) to validate and lay out the
  reasoning graph (`topological_generations` → columns).
- **Guardrails:** citation guard (rule IDs must exist in the loaded Laws, otherwise dropped and
  listed under "Guardrail notes"), `Inconclusive` / review-recommended flags, server-side withholding
  in training mode, human accept / reject on every recommendation.
- Decision labels match SoccerNet **MV-Foul** (severity × action type) so rulings can be scored against expert labels
  (see [Evaluation](#evaluation)).

## Technologies

| Layer | Technologies |
|---|---|
| Frontend | React 18, TypeScript, Vite, React Router, React Flow (reasoning graph), `qrcode` |
| Backend | Python, FastAPI, Uvicorn, Pydantic, `networkx` |
| AI | Google Gemini through the `google-genai` SDK; optional LangSmith tracing |
| Database and storage | SQLite, with uploaded videos stored as files |
| Deployment | One Docker container on Railway, with a persistent volume |
| Tests | pytest, Vitest, React Testing Library |

## Repository layout

```
backend/            FastAPI app (app/), prompts, evaluation, tests
  app/main.py       API routes + serves the built web app
  app/pipeline/     perception, reasoning, graph (networkx), training, mock, runner
  app/prompts/      system prompts for the three Gemini calls
  evals/            evaluation harness for SoccerNet MV-Foul (see its README)
  tests/            backend tests
frontend/           React + Vite + TypeScript (React Flow for the graph)
rules/source/       original IFAB Laws 2026/27 PDF (git-ignored; download link inside)
rules/laws/         Laws 11, 12, 14 as Markdown — the only text RefAI may cite (format in README there)
rules/tools/        extract_law.py: PDF → Law Markdown (needs `pip install pymupdf`, not a runtime dependency)
data/mvfoul/        SoccerNet MV-Foul download instructions (data is under NDA, git-ignored)
TODO.md             deferred data work (Laws → Markdown, MV-Foul import, deploy)
PLAN.md             design plan
EVAL_PLAN.md        evaluation design
docs/               README images: screenshots/, mvp/, prototypes/, QR code; roadmap/ (roadmap PDF)
Dockerfile          single-container build for Railway
```

## Run locally

Prerequisites: Python 3.11+ (3.12 used), Node 20+, a Gemini API key from
[Google AI Studio](https://aistudio.google.com/apikey).

```bash
cp .env.example .env            # then set GEMINI_API_KEY (or MOCK_GEMINI=1 to try the UI without a key)

# backend
cd backend
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload --port 8000

# frontend (second terminal) — dev server proxies /api to :8000
cd frontend
npm install
npm run dev -- --host           # open http://localhost:5173 ; phones on the same Wi-Fi use the Network URL
```

Single-process mode (what production does): `cd frontend && npm run build`, then
`uvicorn app.main:app --host 0.0.0.0 --port 8000` from `backend/` and open http://localhost:8000.

> iCloud note: this folder lives in iCloud Drive, so the local venv and node_modules are kept in
> `backend/.venv.nosync` and `frontend/node_modules.nosync` (symlinked as `.venv` / `node_modules`)
> so iCloud doesn't sync them.

### Tests

```bash
cd backend && .venv/bin/python -m pytest -q
```

Covers the rule loader, graph repair + citation guard, verdict scoring, the training **leak check**
(no decision/graph/explanation before an attempt), per-profile reveal, range requests for video,
multi-view upload limits and cleanup, retry without losing views, and the real Gemini code path
with a fake client, and the evaluation harness. Tests do not call the live Gemini service.

Frontend component tests (Node 20.19+ or 22.12+) and the TypeScript/production build:

```bash
cd frontend
npm ci
npm test
npm run build
```

These tests cover both upload modes, appending and removing views, drag-and-drop, configured
limits, failed upload retries, duplicate-submit protection, and preview URL cleanup. They also
check the reasoning-graph layout: nodes and column captions never overlap, edges flow left to right,
and selecting a node highlights only its own chain of reasoning.

The suites currently have **64 backend tests** and **33 frontend tests**, all passing.
The layout was also checked in a desktop browser at widths from 360 to 1440 px.

## Welcome, accounts and profiles

New visitors start on a landing page with **Get started**, **Sign in**, and **Explore as a guest**.
Creating an account collects a name, email, password, soccer level, and primary use for RefAI. Returning users
sign in with their email and password. Passwords are stored as salted hashes in SQLite and are not
included in profile responses or browser storage. There is no email verification or password recovery flow.
The active profile is remembered on this device through `frontend/src/lib/profile.ts`.

The profile link at the bottom-left, below the lighting controls, opens **Your profile**. Users can edit their account
details, set a new password, and optionally add their role, team / organization, and a short bio. Leave
the new password field blank to keep the current password. On phones, the same card
is in the top bar. Sign out from this profile page to switch accounts.

Both review and training uploads are associated with the active profile. **Case History** lists only
that profile's cases. Existing cases keep their original ownership; older unassigned review cases
are not automatically assigned to a new account. Existing name-only or email-only profiles can add
an email and password from their saved profile on the original device before signing out.

Guest mode creates a separate guest profile and supports both review and training. Signup and login
mention limited guest access, but no guest usage limits are enforced. Creating an account from guest
mode starts a new account with its own history.

SQLite adds the new profile fields automatically on startup, preserving existing profiles, cases,
and attempts. Deploy the frontend and backend together using the existing Dockerfile.

## Uploading multiple camera views

Both **Review Incident** and **Training** accept one or more videos of the **same event**. Select
several files at once or drag them onto the upload area, then add or remove individual views before
submitting. Each view has its own preview, filename and size. One submission creates one case and
one combined analysis, using every accepted view. The result player lets you switch between views;
Training keeps the analysis hidden until you submit your own ruling, as before.

Defaults: **4 views**, **50 MiB per video**, **100 MiB combined video payload** per submission.
The interface reads the actual limits from `/api/health`. Exceeding a limit rejects the submission
rather than silently dropping views. Keep each clip under 30 seconds; duration is advisory, not
validated. Camera angles and slow-motion replays may have different start times and speeds; playback
is independent and observation timestamps belong to the specified view, not a shared timeline.

Uploads go to `POST /api/cases` with multipart fields `video`, `description`, `mode`, and optional
`profile_id`. Repeat the **same `video` field** for each view, in the desired order. Existing clients
sending a single `video` still work; response shape and case IDs are unchanged. For example:

```bash
curl http://localhost:8000/api/cases \
  -F 'mode=review' \
  -F 'video=@clip_0.mp4' \
  -F 'video=@clip_1.mp4'
```

Training requests additionally use `mode=training` and a valid `profile_id`. All files must pass
validation before analysis is queued; failed saves remove the submission's partially saved files.
Existing cases and retries keep all their saved views, even if
the upload limit is later lowered.

## Shared sample case library

In **Review Incident** or **Training**, select **Choose a sample case**, choose one of the five
neutral incident titles, preview its angles, then explicitly start. Previewing makes no model call.
The start button creates a new case belonging to the current account or guest. All its views enter
the existing combined analysis. Training still hides the decision, report, graph and feedback until
that user submits an answer. The result player switches views; History identifies sample cases.
**Upload your videos** remains available and is still the default.

Templates are read-only metadata in `backend/app/sample_manifest.json`. Personal cases share the
immutable video files, but have independent status, referee actions, attempts, feedback and statistics.
Per-profile request UUIDs make network retries and repeated clicks idempotent. Ownership checks use
the prototype's client-supplied profile-ID mechanism; this is not hardened session-based
authorization.

### Prepare the videos

The installer accepts only the **14 publicly available VARS interface demo clips**, from five actions
(3/3/3/2/3 views, 5,811,464 bytes total), pinned to official source revision
`502fb44a76c254e332394f095d54abc830131a44`. Every file has a size and SHA-256 in the manifest.
It does not fetch the gated full MV-Foul dataset, use a dataset password, or copy annotations.

From an activated backend environment:

```bash
cd backend
# Clean environment: fetch the pinned official public demos.
python -m app.sample_assets
# Alternatively import the already downloaded public demo folder:
python -m app.sample_assets --source "$HOME/Desktop/SoccerNet-MVFoul-Samples"
# A custom asset location requires the same SAMPLES_DIR when starting the server:
SAMPLES_DIR=/path/to/sample-assets python -m app.sample_assets
```

The default local destination is `data/sample-library` (git-ignored). Repeating installation verifies
and skips valid files, repairs missing files, and rejects mismatched checksums before replacing a
file. Templates are not inserted into SQLite, so installation/restart cannot duplicate them or reset
personal records. Missing/damaged files and cases over `MAX_VIEWS` appear unavailable with a reason;
they cannot start an analysis and no view is silently removed.

`action_4` actually contains `clip_0`, `clip_1`, **`clip_3`**; the manifest preserves that order.
The accompanying annotations refer to a missing `clip_2`, and their severity/category mapping has not
been verified for expert scoring. Consequently **expert scoring is disabled** for these samples
(`expert_label` remains null). Training comparisons are against RefAI, never presented as an expert
ground truth. `annotations.json` is neither installed nor publicly served. Neutral catalog metadata
contains no verdicts or expert labels.

Source: [official public interface sample directory](https://github.com/SoccerNet/sn-mvfoul/tree/502fb44a76c254e332394f095d54abc830131a44/VARS%20interface/dataset).
Citation: Held et al., *VARS: Video Assistant Referee System for Automated Soccer Decision Making
from Multiple Views*, CVPR 2023. The upstream full MV-Foul dataset requires its NDA/download process;
this feature uses only the already-public interface demos. Public availability is not a grant of
additional redistribution rights; retain the source credit and follow upstream dataset terms for
any additional material. Videos, annotations and dataset credentials stay out of Git.

## Database

RefAI uses one SQLite file, `refai.db`, in `DATA_DIR`. Uploaded videos are stored as files in `DATA_DIR/uploads`,
and the database keeps their paths. The schema is in `backend/app/db.py`.

| Table | What one row is | Main columns |
|---|---|---|
| `profiles` | An account or a guest | `id`, `name`, `email`, `password_hash`, `soccer_level`, `use_case`, `role`, `team`, `bio`, `is_guest`, `created_at` |
| `cases` | One analyzed incident | `id`, `profile_id`, `mode`, `status`, `stage`, `description`, `video_paths`, `perception`, `decision`, `graph`, `referee_action`, `usage`, `error`, `sample_id`, `request_key`, `created_at`, `updated_at` |
| `attempts` | One trainee answer to a training case | `id`, `case_id`, `profile_id`, `answer`, `rationale`, `verdict`, `feedback`, `created_at` |

- A profile has many cases and many attempts. Each profile can submit **one attempt per case**.
- Emails are unique across accounts. `request_key` is also unique, so a repeated sample request doesn't create a second case.
- Structured results such as `perception`, `decision`, `graph`, `verdict` and `feedback` are stored as JSON text.
- On startup, the app adds any missing columns to an older database and keeps its existing data.

## API reference

The backend serves a JSON API under `/api`. FastAPI also generates interactive documentation at `/docs`.

| Method and path | Purpose |
|---|---|
| `GET /api/health` | Status, Gemini model, loaded Laws and upload limits |
| `POST /api/profiles` | Create an account |
| `POST /api/profiles/login` | Sign in with `email` and `password` |
| `POST /api/profiles/guest` | Create a guest profile |
| `GET /api/profiles/{profile_id}` | Get a profile |
| `PUT /api/profiles/{profile_id}` | Update a profile, optionally with a new `password` |
| `GET /api/profiles/{profile_id}/stats` | Training statistics: average points, accuracy and common mistakes |
| `GET /api/samples` | List the sample cases, with view counts and availability |
| `GET /api/samples/{sample_id}/video/{view}` | Preview one sample video |
| `POST /api/samples/{sample_id}/cases` | Start a case from a sample: `profile_id`, `mode`, `request_id` (UUID) |
| `POST /api/cases` | Upload videos and start an analysis |
| `GET /api/cases` | List cases, filtered by `profile_id` and `mode` |
| `GET /api/cases/{case_id}` | Get a case's progress and results |
| `GET /api/cases/{case_id}/video/{view}` | Play one video from a case |
| `POST /api/cases/{case_id}/action` | Record the referee's choice: `accept`, `more_review` or `reject` |
| `POST /api/cases/{case_id}/retry` | Retry a failed analysis |
| `POST /api/cases/{case_id}/attempts` | Submit a training answer: `profile_id`, `severity`, `action_type`, `restart`, `rationale` |
| `GET /api/rules` | List the loaded Laws and their sections |
| `GET /api/rules/{law_id}` | Get the text of one Law |

- `mode` is `review` or `training`. Analysis runs in the background, so clients poll `GET /api/cases/{case_id}` until
  `status` is `done` or `error`.
- Training results stay hidden until the profile submits an attempt.
- View numbers start at 0, and video endpoints support Range requests so players can seek.
- Requests for a case started from a sample need the owner's `profile_id`.
- Repeating a sample request with the same `request_id` returns the same case. Using that ID for a different sample or
  mode returns 409.

## Evaluation

`backend/evals/` scores the Gemini pipeline against expert labels from the **SoccerNet MV-Foul** test split (301 incidents).
We changed one thing at a time on a 43-incident development set and kept a change only if it beat the run-to-run noise.

| Metric (development set, average of 2 runs) | Baseline | + Contact checklist prompt | + 5 frames per second |
|---|---|---|---|
| Overall score (mean of the two balanced accuracies) | 40.5% | 46.2% | **48.9%** |
| Action type, balanced accuracy | 45.2% | 58.6% | **63.0%** |
| Action type, accuracy | 32.6% | 47.7% | **62.8%** |
| Card severity, balanced accuracy | 35.8% | 33.8% | 34.8% |
| Tokens per incident | 13.8k | 14.1k | 17.6k |

- **What helped:** a prompt that makes Gemini report contact facts, such as standing or sliding and the body part used, and
  sampling 5 video frames per second instead of 1. Both improved action-type accuracy.
- **What didn't:** adding a card-severity rubric to the reasoning prompt. Card severity is still the main weakness.
- **Status:** these are development-set results. They have not been confirmed on the 258 held-out incidents. The app still
  uses the baseline prompt and Gemini's default frame rate. The tested prompt is `backend/evals/prompts/perception_p4a.md`,
  and `VIDEO_FPS=5` turns on the higher frame rate.

See `backend/evals/README.md` for how to run it and `EVAL_PLAN.md` for the design.

## Environment variables

| Name | Default | Purpose |
|---|---|---|
| `GEMINI_API_KEY` | — | Google AI Studio key (required unless mock) |
| `GEMINI_MODEL` | `gemini-3.8-flash` | Any Gemini model that accepts video |
| `MOCK_GEMINI` | `0` | `1` = canned responses for UI work (banner shown) |
| `RULE_IDS` | `L11,L12,L14` | Laws sent to the model |
| `VIDEO_FPS` | unset (Gemini's default, 1) | Frames per second Gemini samples from each video |
| `MAX_VIEWS` | `4` | Maximum camera views accepted per new submission |
| `MAX_UPLOAD_MB` | `50` | Per-video size limit in MiB |
| `MAX_TOTAL_UPLOAD_MB` | `100` | Combined video payload size limit per submission in MiB (excludes multipart overhead) |
| `DATA_DIR` | `./data` | SQLite DB + uploads (Railway volume) |
| `SAMPLES_DIR` | `<repo>/data/sample-library` locally; `/app/sample-assets` in Docker | Read-only public sample videos, separate from personal data |
| `SOCCERNET_PASSWORD` | — | MV-Foul download (see `data/mvfoul/README.md`) |
| `LANGSMITH_TRACING` | `false` | `true` = send traces to LangSmith (needs `LANGSMITH_API_KEY`) |
| `LANGSMITH_API_KEY` | — | LangSmith API key |
| `LANGSMITH_PROJECT` | `default` | LangSmith project the traces go to |

### LangSmith tracing (optional)

With `LANGSMITH_TRACING=true`, each case becomes one trace in LangSmith:
`refai.case` → `perception` (`gemini.upload_video` per view, `gemini:perception`) → `reasoning`
(`gemini:reasoning`) → `graph_check` (citation-guard warnings). Each training submission is a
`refai.feedback` trace. The `gemini:*` runs are LLM runs with the full prompt, parsed JSON output and
token counts (including thinking tokens). Video bytes are never sent, only a `[video file …]`
placeholder; prompts, observations, decisions and trainee answers are sent. Tracing is a no-op when off,
works in mock mode too, and is disabled in the test suite (see `backend/app/tracing.py`).

## Deploy (Railway) + QR code

1. Push this folder to a GitHub repo (`.env`, data and the PDF are git-ignored).
2. Railway → New Project → Deploy from GitHub repo. It builds the `Dockerfile`.
3. Add a **volume** mounted at `/app/data` (keeps the DB and uploaded clips across deploys).
4. Variables: `GEMINI_API_KEY`, optionally `GEMINI_MODEL`, `RULE_IDS`, and the `LANGSMITH_*` trio for tracing.
5. Settings → Networking → Generate Domain. Open `https://<domain>/share` and project the QR code.

The Docker build installs and checksum-verifies all 14 pinned public samples into
**`/app/sample-assets`**. No manual video upload or post-deploy seed command is needed for this image.
The image build requires outbound access to `raw.githubusercontent.com` and deliberately fails on
missing/mismatched assets. Keep the personal-data Volume at **`/app/data`**; mounting a Volume over
the sample directory would hide the packaged videos. If overriding `SAMPLES_DIR`, prepare that
location with the installer before release and ensure it persists at the same path across restarts.

`/share` is public even before login. Its QR contains only the current origin (the deployed HTTPS
home page), with no profile IDs, tokens or personal cases. Visitors then use the normal welcome,
sign-in or guest flow. A clickable URL and copy button remain available; localhost shows a warning.
There is no separate mobile app or mobile deployment: the same site adapts to a phone browser.

The live site currently accepts up to **3 views** per case, because `MAX_VIEWS` is set to `3` on Railway. The code default is 4.
All five sample cases need `MAX_VIEWS` to be at least 3.

After a deployment, check that `/api/samples` reports all five samples as available and that `/share` shows the public HTTPS
address.

## Known limitations

- Even with multiple camera angles, Gemini's video perception can miss contact details, so the
  `Inconclusive` / "Review recommended" flags are shown prominently. RefAI is advisory only.
- Only Laws 11, 12 and 14 are loaded (`RULE_IDS`); citations are at section level (e.g. `L12.4`), and
  L12.4 (Disciplinary action) is long, so card decisions all cite that one section. If `rules/laws/` is
  empty, analyses run **ungrounded** (UI banner; citations marked unverified).
- No clip-duration check on upload (keep clips ≤ 30 s); size limit only.
- Sign-in uses email and password with no email verification or recovery flow; SQLite is single-instance — fine for a prototype.
- MV-Foul clips, labels and the password never go in the public repo. Before serving MV-Foul clips
  publicly, check the NDA. Citation: Held et al., *VARS: Video Assistant Referee System for Automated
  Soccer Decision Making from Multiple Views*, CVPR 2023.

# 3. Original shared MVP

**Source code:** [github.com/Allen-J0421/RefAI-MVP-TAC459](https://github.com/Allen-J0421/RefAI-MVP-TAC459)
(`RefAI_MVP.ipynb`, `requirements.txt`, `.env.example`, `data/incidents.csv`, `rules/law-12-fouls-and-misconduct.md`)

The MVP is a text-only referee assistant built from class concepts. The user types a description of an
incident, optionally with the on-field call, and gets a card recommendation with an explanation grounded in IFAB Law 12.

1. **Text preprocessing (Class 2):** splits Law 12 into 24 section chunks with IDs such as `L12.1`, and cleans the text.
2. **Embeddings and retrieval (RAG, Class 12):** `all-MiniLM-L6-v2` embeds the chunks; cosine similarity picks the
   most relevant sections, with L12.1 (careless / reckless / excessive force) always included. Text that matches no
   section is refused without calling the model.
3. **Prompt engineering (Class 11):** Gemini (`gemini-3.8-flash`) returns a JSON ruling (offence, card, explanation,
   cited rules) and checks the on-field call (`supports` / `contradicts` / `insufficient_evidence`).
4. **Guardrail:** invalid labels become `inconclusive` and citations to rules that were not retrieved are removed.
5. **Evaluation (Class 3) and UI:** accuracy against five SoccerNet MV-Foul expert labels, plus a Gradio interface.

<img src="docs/mvp/mvp-ui-result.jpg" alt="RefAI MVP Gradio interface recommending a red card for a late studs-up tackle" width="720">

*The MVP's Gradio interface. A late, studs-up sliding tackle shown a yellow card: the MVP recommends a red card,
says the on-field call is contradicted, and cites L12.1.*

**What we learned:** on the five dataset incidents the MVP scored 0/5. Every answer was `inconclusive` because the
short annotation text ("Tackle… contact on the opponent's lower body") has no severity cues such as speed or studs.
With a detailed, referee-style description (above) it gives a confident, rule-grounded ruling. The details that decide a
card are in the footage, so every prototype moved from text to video.

# 4. Three small-group prototypes

All three prototypes analyse SoccerNet MV-Foul video with Gemini and ground the ruling in IFAB Law 12.

### Prototype 1 — Review an existing call, with a second judge

**Source code and design:** [Google Drive folder](https://drive.google.com/drive/folders/1nxTSOEfOZ8A3oGduTDjSgOcmf9U7L2_M?usp=sharing)
(Colab notebook `referee_assistance_gemini_adc.ipynb`, rule files, clips and the UI / systems design document)

Evaluates an existing referee call from video. It trims and mutes the footage around the chosen moment, assesses the
viewing conditions, and asks Gemini to check the call against the provided rules. A second, independent Gemini judge
reviews the footage and validates the first assessment. This adds transparency and a safeguard for insufficient
evidence, but it is limited to a single camera angle and needs an existing call.

<img src="docs/prototypes/prototype1-design.jpg" alt="Prototype 1 design: workspace header and Clip and Call step" width="520">

### Prototype 2 — Multi-angle ruling, reasoning graph and training mode (basis of the final product)

**Source code and design:** [Google Drive folder](https://drive.google.com/drive/folders/1im8cMjzYXFzfG_qPf4U6r0Avw7xcznqj?usp=sharing)
(code snapshot of this repository and 12 UI mockups)

Accepts up to four camera angles and returns an AI-generated ruling, card recommendation and explanation. A
knowledge / reasoning graph connects visual evidence, rules, inferences and the final recommendation, so the user can
follow every step. A training mode lets referees submit their own decision before seeing RefAI's and then get
personalised feedback.

<img src="docs/prototypes/prototype2-incident-review.jpg" alt="Prototype 2 mockup: incident review with RefAI call, decision report and reasoning graph" width="720">

### Prototype 3 — Card recommendation scored against expert labels

**Source code and design:** [Google Drive folder](https://drive.google.com/drive/folders/14sy1uc_zEmsmDYfiUAp409yO3ix9SJyb?usp=drive_link)
(FastAPI app `refai_prototype/`, Colab launcher and 4 UI design PDFs)

Sends multi-angle footage to Gemini for a no-card / yellow / red / inconclusive recommendation under Law 12, then compares
it with independent expert labels that are never shown to the model. It tracks agreement rate and response time, which
gives a quantitative evaluation. It is limited to five incidents, all of them fouls, and has no section-level citations.

<img src="docs/prototypes/prototype3-workstation.jpg" alt="Prototype 3 design: incident review workstation with expert reference comparison" width="720">

### Why the final product builds on Prototype 2

Prototype 1 emphasises validation and reliability but offers limited functionality. Prototype 2 has the most complete
user experience, but needed more processing and evaluation work. Prototype 3 measures model performance but has a limited
user experience. We chose Prototype 2 as the foundation, then added an [evaluation harness](#evaluation) that scores
rulings against expert labels (as Prototype 3 did), plus accounts, guest access, sample cases, citation guardrails and a
refined UI.

# 5. Final product roadmap

Full two-page roadmap: [Google Drive PDF](https://drive.google.com/file/d/1Fnp3ZeLv4un8SnYmXqn7-jwyzQ6y1_7m/view?usp=sharing)
· [copy in this repo](docs/roadmap/RefAI-Final-Product-Roadmap.pdf)

**Motivation (why).** Referees make split-second decisions with limited information, and inconsistent rulings affect
fairness. Professional leagues use VAR and Hawk-Eye, but smaller leagues can't afford them. RefAI brings similar,
explainable decision support to more levels of play, and the referee always makes the final decision.

**Target users and problems.** Amateur leagues, high school and university athletic programs that already record or
livestream matches, and referees and officiating associations (for decision support and training). The pain points
are inconsistent refereeing, and referees deciding from short clips filmed from poor angles.

**Solution.** MVP (text + RAG + Gemini) → three video prototypes → final product on Prototype 2 (see sections 3 and 4).

**Final product and technical design.** React web app and Python FastAPI. Gemini first turns the footage into timestamped
observations; a separate reasoning call applies the loaded Laws and returns a recommendation and reasoning graph;
NetworkX validates and repairs the graph and a citation guard checks every rule ID. SQLite and file storage keep accounts,
case history and training attempts. On the SoccerNet MV-Foul development set, with LangSmith tracing, a contact-checklist
prompt and sampling at 5 frames per second raised the overall score from 40.5% to 48.9% and action-type accuracy from 32.6%
to 62.8%. Card-severity balanced accuracy (34.8%) is still the main weakness.

**Metrics.**

- *Accuracy and reliability:* agreement with expert labels, foul and card accuracy, review completion rate, processing latency.
- *Adoption and engagement:* user and organisation sign-ups, matches reviewed, weekly / monthly active users, reviews per user.
- *Retention and satisfaction:* return rate after the first review, 7- and 30-day retention, satisfaction ratings and surveys
  on clarity, usefulness and trust, subscription renewal.
- *Outcomes:* fewer incorrect decisions with AI assistance, how often assistance is used, human–AI agreement rate.

**Go-to-market.** Recruit amateur soccer leagues and university athletics programs that already record matches,
through league administrators and referee associations. Simulate live reviews on recorded matches and measure decision
time, how often footage is usable, and whether officials make fewer errors on clips assessed by experienced referees.
If reviews improve decisions within an acceptable stoppage, work with league organisers on when officials may request a
review.

**Risks and trade-offs.** Detailed analysis helps difficult calls, but slow reviews disrupt play, so we measure the time
from request to decision and let the original call stand if a review fails or takes too long. A single sideline angle may
miss the contact, so RefAI flags inconclusive footage and makes the replay and reasoning easy to inspect. More cameras
improve coverage but raise the cost for small leagues.
