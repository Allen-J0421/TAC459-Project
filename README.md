# RefAI — Rule-Grounded Review, Referee Training & Reasoning Graph

TAC 459 capstone prototype (Team 3 · BrainTrust). RefAI helps soccer referees review disputed plays:
upload one or more views of the same incident, and RefAI recommends a ruling with an explanation, the Laws it relies on, and an
interactive **reasoning graph** (Evidence → Rule → Inference → Decision). The referee keeps the final call.

**Referee Training mode:** RefAI analyses the uploaded views together but keeps its decision hidden on the server. The trainee
watches, submits a ruling + rationale, then gets a You-vs-RefAI comparison, personalised coaching
(based on their history), and the reasoning graph with what they covered / missed highlighted.

## Try it on your phone

Scan the code with your phone camera, or open
**[tac459-project-production.up.railway.app](https://tac459-project-production.up.railway.app)**.

<a href="https://tac459-project-production.up.railway.app"><img src="docs/refai-qr.png" alt="QR code that opens the RefAI website" width="240"></a>

RefAI is a mobile-friendly website, so there is nothing to install. Choose **Explore as a guest**, then open
**Review Incident** or **Training** and pick a sample case. You don't need your own video.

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
- Decision labels match SoccerNet **MV-Foul** (severity × action type) so expert labels can be compared later.

## Repository layout

```
backend/            FastAPI app (app/), prompts, tests
  app/main.py       API routes + serves the built web app
  app/pipeline/     perception, reasoning, graph (networkx), training, mock, runner
  app/prompts/      system prompts for the three Gemini calls
frontend/           React + Vite + TypeScript (React Flow for the graph)
rules/source/       original IFAB Laws 2026/27 PDF (git-ignored; download link inside)
rules/laws/         Laws 11, 12, 14 as Markdown — the only text RefAI may cite (format in README there)
rules/tools/        extract_law.py: PDF → Law Markdown (needs `pip install pymupdf`, not a runtime dependency)
data/mvfoul/        SoccerNet MV-Foul download instructions (data is under NDA, git-ignored)
TODO.md             deferred data work (Laws → Markdown, MV-Foul import, deploy)
PLAN.md             design plan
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
with a fake client. Tests do not call the live Gemini service.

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

Account API additions:

- `POST /api/profiles`: create a profile with `name`, `email`, `password`, `soccer_level`, and `use_case` (plus optional `role`, `team`, `bio`). Legacy name-only requests still work.
- `POST /api/profiles/login`: sign in with `email` and `password`.
- `POST /api/profiles/guest`: create a guest profile.
- `PUT /api/profiles/{id}`: save the editable profile fields, optionally including a new `password`.
- `GET /api/cases?profile_id={id}`: list cases belonging to that profile.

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

The API remains `POST /api/cases` with multipart fields `video`, `description`, `mode`, and optional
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
No database migration is needed. Existing cases and retries keep all their saved views, even if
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
the existing prototype's client-supplied profile-ID mechanism; this is not hardened session-based
authorization. No new login system is introduced.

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

Sample API:

- `GET /api/samples`: neutral catalog, view counts, availability and source credit; no AI call.
- `GET /api/samples/{sample_id}/video/{view}`: public preview, zero-based manifest index, supports Range.
- `POST /api/samples/{sample_id}/cases`: JSON `profile_id`, `mode` (`review` or `training`), `request_id` (UUID).
  Returns the personal case ID. Reusing the same per-profile UUID returns the same case; changing
  sample/mode with that UUID returns 409. Unknown IDs, invalid profiles, bad modes and unavailable
  assets have explicit errors.
- Sample case detail/video/action/retry requests require the owning `profile_id` query parameter;
  training attempts use the existing body field. Legacy uploaded case clients remain compatible.

The additive startup migration adds nullable sample/request fields and a unique request index to
existing databases. It preserves profiles, uploaded cases, attempts and video paths.

## Environment variables

| Name | Default | Purpose |
|---|---|---|
| `GEMINI_API_KEY` | — | Google AI Studio key (required unless mock) |
| `GEMINI_MODEL` | `gemini-3.8-flash` | Any Gemini model that accepts video |
| `MOCK_GEMINI` | `0` | `1` = canned responses for UI work (banner shown) |
| `RULE_IDS` | `L11,L12,L14` | Laws sent to the model |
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

The existing Docker build installs and checksum-verifies all 14 pinned public samples into
**`/app/sample-assets`**. No manual video upload or post-deploy seed command is needed for this image.
The image build requires outbound access to `raw.githubusercontent.com` and deliberately fails on
missing/mismatched assets. Keep the personal-data Volume at **`/app/data`**; mounting a Volume over
the sample directory would hide the packaged videos. If overriding `SAMPLES_DIR`, prepare that
location with the installer before release and ensure it persists at the same path across restarts.

`/share` is public even before login. Its QR contains only the current origin (the deployed HTTPS
home page), with no profile IDs, tokens or personal cases. Visitors then use the normal welcome,
sign-in or guest flow. A clickable URL and copy button remain available; localhost shows a warning.
There is no separate mobile app or mobile deployment: the same site adapts to a phone browser.

For multi-view uploads, an existing Railway variable `MAX_VIEWS=2` continues to enforce a two-view
limit. Set it to `4` during your next deployment if you want four views; changing the code default
does not override an explicitly configured variable. Optionally set `MAX_TOTAL_UPLOAD_MB` to adjust
the combined payload limit. All three upload limits must be positive integers. This feature does
not change your production environment variables automatically.

### Release and classroom acceptance

This PR does not merge itself, change Railway variables, or deploy production. The currently running
Railway site can differ from repository `main`; read-only inspection at implementation time showed
an older upload UI/API without the latest account and multi-view limit fields. Local PR validation
does not establish that production already contains this change.

After team review and merge, use the normal Railway build/deploy process and check its logs for
`14 installed` (or verified existing clips). Preserve the `/app/data` Volume and existing Gemini and
tracing settings. Set `MAX_VIEWS` to at least `3` to enable all five samples (`4` is the default);
an explicit old value of `2` enables only the two-view sample. Check `/api/samples` reports all five
available and that `/share` displays the actual public HTTPS origin. No dataset access code is needed.

On a real iPhone/Safari and Android/Chrome, use the camera to scan the projected QR, then:

1. Enter through welcome → sign in/register or guest, without a presenter profile being carried over.
2. Choose a sample in Review, play/scrub every view, start, and inspect the combined report/graph.
3. In Training choose a sample, confirm the answer is hidden, submit a ruling/rationale and see feedback.
4. Verify personal history, upload a single video and multiple views, and check keyboard/navigation
   do not obscure controls. Repeat from a second account to confirm an independent fresh attempt.

Real-device scanning/playback and one intentionally authorized real Gemini run remain release
acceptance checks. Mock responses demonstrate the workflow, not model accuracy.

### Validation for this change

Current checks: **56 backend tests, 27 frontend tests, TypeScript and production build**. There is
no lint script configured in this repository. Baseline: 46 backend tests, 18 frontend tests and the production build passed on the latest main at
implementation start (`c4c64a4`). Updated automated coverage includes sample installation/checksums,
concurrent idempotency, two-user isolation, legacy migration/restart, all-view fake-model perception,
failure/retry, hidden training data, catalog errors and actual QR decoding. Tests never call Gemini.

Local verification used Python 3.14.2, Node 22.17.1, and the Codex in-app browser with the built app,
FastAPI, a separate SQLite database and mock Gemini. The public QR, selected library, Review report/graph and Training feedback had no whole-page
horizontal overflow at **360, 390, 430, 768 and 1440px**. Registration, account return, guest entry,
profile save, independent histories, sample preview/view switching, Review, Training and the existing
add/remove/upload flow were exercised. The browser-rendered QR screenshot was decoded to the exact
local origin; the QR unit test separately decodes the production HTTPS URL with the same options.

A clean directory fetched and verified all 14 official files; repeat import skipped all 14. Actual
server restart verification preserved the same isolated database and asset directory; every real video
also passed a Range request after restart. A missing-key error was shown in the mobile UI, then the
same case successfully retried after restoring mock mode. This is local
browser/viewport evidence, not real iOS/Android device evidence. No separate WebKit environment was
available. The Docker daemon was unavailable, so a full container build was not run; its asset
installer and production frontend build were validated separately. Existing npm audit findings and
the Vite chunk-size warning are baseline issues, outside this feature.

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
