# RefAI Prototype: Rule-Grounded Review, Referee Training Mode, Reasoning Graph

## Context
This is the TAC 459 capstone for Team 3 (BrainTrust). The team MVP, per `project/TAC 459 Group 3 Roadmap.docx`, sends a clip to Gemini and gets back a structured ruling. This prototype builds the pitch mockup (`project/Screenshot 2026-11-22…png`): review a disputed play, then get a recommendation with an explanation and cited Laws. It adds two features:

1. **Referee Training mode.** The AI analyzes a clip and **keeps its verdict hidden on the server**. The trainee watches the clip and submits a decision with a rationale. The AI then compares the trainee's answer to its own analysis and gives personalized feedback.
2. **Reasoning graph** on every result page, in both normal and training mode. It is an evidence-chain DAG (Evidence → Rule → Inference → Decision) that helps explain the AI's decision.

**Course constraints**, from `11.9.26_AI_Capstone_Final_Product_Roadmap_Updated.pdf` and your note:
- At least one real frontier-model API call.
- By December, a **working website deployed on a simple platform (Railway)** and a **mobile-friendly page reachable by QR code**. No native app is needed.
- The public repo needs a `.env.example` and must contain no keys.

**Decisions so far:**
- Build standalone in `project/workspace/`.
- Lightweight name-only profile for personalization.
- No evaluation or Braintrust work.
- **No RAG.** Rules are grounded in a folder of Markdown files in the repo.
- **Data processing is deferred to a TODO list.** For now, raw sources only get placed into folders.

**Data sources (raw only for now)**
- **Rules:** IFAB Laws of the Game 2026/27, double-page PDF: `https://downloads.theifab.com/downloads/laws-of-the-game-202627-double-pages?l=en` (about 10 MB or more, appears to be a direct PDF).
- **Clips and labels:** SoccerNet **MV-Foul** (`SoccerNet/sn-mvfoul`).
  - Multi-view clips: 2 or more live views plus at least one replay.
  - Labels:
    - **Severity:** No Offence, Offence + No Card, Offence + Yellow, Offence + Red.
    - **Action type:** Standing Tackle, Tackle, Holding, Pushing, Challenge, Dive, High Leg, Elbowing.
  - Access: `pip install SoccerNet`, plus a **password you get by signing the NDA form** linked from the repo README.

## Class content used
- **Class 7 knowledge graph (`networkx`)** validates the reasoning graph and lays it out:
  - check that it is a DAG
  - assign columns with `topological_generations`
  - serialize it with `node_link_data`

Nothing else from the demos fits naturally:
- Retrieval and embeddings are dropped along with RAG.
- The demo models (GPT-2, BERT-SQuAD, BART-MNLI) are not instruction-tuned, or they duplicate what Gemini already does.

The Gemini client, structured output, and prompts are all new code.

## Architecture
A single Railway service. FastAPI serves both the API and the built React app, so the site has one URL and one QR code.

```
React (Vite) mobile-first web app  ──/api──▶  FastAPI
                                             ├─ 1 Perception : Gemini + video (Files API) → timestamped observations, incident time
                                             ├─ 2 Rule context: load rules/laws/*.md (relevant Laws) into the prompt with their IDs
                                             ├─ 3 Reasoning  : Gemini (text) → Decision + ReasoningGraph JSON
                                             ├─ 4 Graph check: networkx validate / repair / layout + citation guard
                                             ├─ 5 Training   : Gemini (text) compares trainee vs AI → feedback JSON
                                             └─ SQLite (Railway volume): profiles, cases, attempts
```

**Gemini usage**
- Only call 1 sends video. Calls 3 and 5 are small text-only calls.
- Model comes from `GEMINI_MODEL` (default `gemini-3.8-flash`).
- SDK: `google-genai`, using `response_mime_type="application/json"` with a Pydantic `response_schema`.

**Rule grounding**
- `rules/laws/` holds one `.md` file per Law. Each file has YAML front-matter with `id` (e.g., `L12`), `title`, and section anchors (e.g., `L12.1`).
- `rules_loader.py` reads them at startup. The reasoning prompt receives the relevant Laws (default 11, 12, 14), each with its IDs.
- The **citation guard** only accepts `rule_id`s that exist in the loaded files.
- Until the Markdown files are written (see TODO), the loader returns nothing. In that case the UI shows a "rules not loaded, ungrounded" warning.

## Workspace layout (`project/workspace/`)
```
README.md   TODO.md   Dockerfile   .gitignore   .env.example
rules/
  source/laws-of-the-game-2026-27-double-pages.pdf   # original file, placed first
  laws/                                              # *.md per Law, TODO
data/
  mvfoul/README.md      # how to download (NDA password); clips land here, gitignored
  uploads/  refai.db    # runtime, gitignored
backend/
  requirements.txt
  app/main.py           # routes, CORS, BackgroundTasks, serves frontend/dist
  app/config.py  app/db.py  app/schemas.py
  app/rules_loader.py
  app/pipeline/perception.py  reasoning.py  graph.py  training.py
  app/prompts/perception.md  reasoning.md  feedback.md
  tests/
frontend/   (React + Vite + TypeScript, mobile-first CSS)
  src/pages/Review.tsx  Training.tsx  CaseResult.tsx  History.tsx  Rules.tsx
  src/components/ReasoningGraph.tsx  DecisionReport.tsx  PipelineStepper.tsx
                ClipPlayer.tsx  TrainingForm.tsx  FeedbackCard.tsx
  src/lib/api.ts  types.ts
```

## Key design details
**Decision schema** is aligned to the MV-Foul labels, so the AI, the trainee, and the expert label (later) compare one-to-one:
- `severity`: the 4 classes above, plus `Inconclusive` (AI only)
- `action_type`: the 8 classes above, plus `Other`
- `restart` (optional): e.g., penalty kick vs direct free kick
- `confidence`, `review_recommended`, `key_factors[]`, `cited_rules[]`, `explanation`

**ReasoningGraph JSON**
- `nodes`: `{id, type: evidence|rule|inference|decision, label (≤8 words), detail, timestamp_s?, rule_id?, confidence}`
- `edges`: `{source, target, relation: supports|contradicts|applies_to|leads_to}`

`graph.py` (networkx) then:
- drops dangling edges and breaks cycles
- applies the citation guard
- makes sure every node reaches the decision
- assigns each node a `layer` from `topological_generations`
- falls back to a simple graph built from `key_factors` if the graph can't be repaired

**Normal review flow** (matches the mockup)
1. Upload a clip and an optional description, then tap "Analyze with RefAI".
2. A pipeline stepper (Input → Perception → Rules → AI Reasoning → Human Review) updates by polling `GET /api/cases/{id}`.
3. The decision report shows the recommendation, explanation, key factors, and cited rules.
4. The reasoning graph appears below the report.
5. Accept / Request More Review / Reject buttons call `POST /api/cases/{id}/action`.

There are also History and Rules tabs. The Rules tab renders the Markdown Laws.

**Training mode (detect and hide)**
- `POST /api/cases` with `mode=training` runs the full pipeline in the background.
- Until an attempt exists, `GET /api/cases/{id}` returns only `status` and `incident_timestamp_s` (shown as a "watch around 0:07" cue). The decision, explanation, and graph are **never sent to the client before submission**.
- The trainee submits severity and action-type pickers plus a free-text rationale via `POST /api/cases/{id}/attempts`. The response contains:
  - **Deterministic verdict score:** whether severity and action type match the AI's.
  - **Gemini feedback (text-only call):**
    - Inputs: the AI analysis and graph, the trainee's answer, and a short history summary (last N attempts and weakest categories, from SQLite).
    - Output: `{assessment, strengths[], gaps[], misconceptions[], rule_refs[], personalized_tip, score, addressed_node_ids[], missed_node_ids[]}`
  - **Reveal:** the full report and graph, with an **overlay** built from the feedback node IDs. Nodes the trainee addressed are highlighted, and missed nodes are dashed.
- Profile: `POST /api/profiles {name}`. The ID is kept in `localStorage` (wrapped in try/catch). `GET /api/profiles/{id}/stats` returns attempts and accuracy by category, shown on the Training page.

**Reasoning graph UI**
- Built with `@xyflow/react` (React Flow), which supports touch pan and zoom on phones.
- Node positions come from the server-assigned `layer`. Edges are colored by relation.
- Tapping a node opens its detail:
  - Evidence node: **seeks the clip to its timestamp**.
  - Rule node: shows that rule section from the Markdown.

**Video**
- Clips are served via `FileResponse` with range support, so seeking works on mobile Safari.
- Upload limit: about 50 MB and 30 seconds or less.
- Multi-view (`MAX_VIEWS`) applies to MV-Foul cases once they are imported. Uploaded clips are single-view.

## Implementation steps
0. **First action after approval:** write this plan to `project/workspace/PLAN.md`, then pause so you can review it there before any other files are created.
1. **Workspace setup and sources.**
   - Create the layout, `.gitignore`, `.env.example` (`GEMINI_API_KEY`, `GEMINI_MODEL`, `MAX_VIEWS`, `SOCCERNET_PASSWORD`), and `data/mvfoul/README.md` (download instructions).
   - **Download the original IFAB PDF into `rules/source/` and give it to you first.**
   - Write `TODO.md` (below).
2. **Backend:** config, SQLite, schemas, `rules_loader.py`, perception, reasoning, `graph.py`, case endpoints, background pipeline.
3. **Frontend:** Review flow, stepper, report, ReasoningGraph with video seek, History and Rules pages.
4. **Training mode:** withholding, attempts endpoint, feedback, profile stats, graph overlay.
5. **Packaging:**
   - Dockerfile (multi-stage: build `frontend/dist`, then a Python image running uvicorn).
   - README with setup, run, and Railway deploy steps (volume mounted at `data/`, env vars).
   - QR code generated for the deployed URL.

## TODO.md (deferred; you'll be told next steps after step 1)
- [ ] Convert the IFAB PDF into `rules/laws/*.md` (start with Laws 11, 12, 14), with front-matter IDs and section anchors. Hand-check Law 12.
- [ ] Sign the SoccerNet NDA, get the password, download the MV-Foul **test** split into `data/mvfoul/`, and inspect `annotations.json`.
- [ ] Import a curated, labeled MV-Foul subset as library cases, and pre-analyze them. This enables the training-mode "Expert" column and multi-view.
- [ ] Deploy to Railway, then test on a phone through the QR code.
- [ ] Check the MV-Foul NDA before serving its clips on the public site. If it isn't allowed, use uploaded clips only in public.

## Verification
- **pytest:**
  - `graph.py` handles malformed, cyclic, and hallucinated-`rule_id` input: it repairs the graph or falls back.
  - Verdict scoring is correct.
  - `rules_loader` parses a fixture `.md` file.
  - API tests run with Gemini mocked.
- **Leak check:** `curl /api/cases/{training_id}` before submission contains no decision, explanation, or graph fields.
- **Local end-to-end:**
  1. Run `npm run build` in `frontend/`.
  2. Start `uvicorn app.main:app --host 0.0.0.0`.
  3. Open the site on desktop, and on a phone over the LAN using its IP address.
  4. Review an uploaded clip: confirm the stepper, report, and graph, and that tapping an evidence node seeks the video.
  5. In Training, confirm the verdict is hidden. Submit a deliberately wrong call and check the feedback and overlay.
  6. Submit a second attempt and check that the tip references earlier weak categories.
- **Real Gemini call:** confirm it runs, and log token usage per call.
- **After deploy:** scan the QR code on a phone and repeat steps 4 and 5.

## Known limitations to document
- Single uploaded angle. Gemini's video perception may miss contact details, so the "inconclusive" flag is shown prominently.
- The AI is advisory. The referee makes the final call.
- MV-Foul clips, labels, and the password never go in the public repo. Cite VARS (Held et al., CVPR 2023) in the README.
- SQLite on a Railway volume is a single instance, which is fine for a prototype.
