# RefAI — Rule-Grounded Review, Referee Training & Reasoning Graph

TAC 459 capstone prototype (Team 3 · BrainTrust). RefAI helps soccer referees review disputed plays:
upload a clip, and RefAI recommends a ruling with an explanation, the Laws it relies on, and an
interactive **reasoning graph** (Evidence → Rule → Inference → Decision). The referee keeps the final call.

**Referee Training mode:** RefAI analyses a clip but keeps its decision hidden on the server. The trainee
watches, submits a ruling + rationale, then gets a You-vs-RefAI comparison, personalised coaching
(based on their history), and the reasoning graph with what they covered / missed highlighted.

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
and the real Gemini code path with a fake client.

## Environment variables

| Name | Default | Purpose |
|---|---|---|
| `GEMINI_API_KEY` | — | Google AI Studio key (required unless mock) |
| `GEMINI_MODEL` | `gemini-3.8-flash` | Any Gemini model that accepts video |
| `MOCK_GEMINI` | `0` | `1` = canned responses for UI work (banner shown) |
| `RULE_IDS` | `L11,L12,L14` | Laws sent to the model |
| `MAX_VIEWS` | `2` | Camera views per case sent to Gemini |
| `MAX_UPLOAD_MB` | `50` | Upload size limit |
| `DATA_DIR` | `./data` | SQLite DB + uploads (Railway volume) |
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

## Known limitations

- Single uploaded camera angle; Gemini's video perception can miss contact details, so the
  `Inconclusive` / "Review recommended" flags are shown prominently. RefAI is advisory only.
- Only Laws 11, 12 and 14 are loaded (`RULE_IDS`); citations are at section level (e.g. `L12.4`), and
  L12.4 (Disciplinary action) is long, so card decisions all cite that one section. If `rules/laws/` is
  empty, analyses run **ungrounded** (UI banner; citations marked unverified).
- No clip-duration check on upload (keep clips ≤ 30 s); size limit only.
- Profiles are name-only (no authentication); SQLite is single-instance — fine for a prototype.
- MV-Foul clips, labels and the password never go in the public repo. Before serving MV-Foul clips
  publicly, check the NDA. Citation: Held et al., *VARS: Video Assistant Referee System for Automated
  Soccer Decision Making from Multiple Views*, CVPR 2023.
