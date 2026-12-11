# RefAI eval / verification loop on SoccerNet MV-Foul

**Status (2026-12-09):**
- **Built and tested:** `backend/evals/` (mvfoul, splits, run, metrics, report, compare, README) and `tests/test_evals.py`.
- **Smoke-tested** on 3 real dev actions.
- **Not built yet:** `langsmith_sync.py` (§5) and `gates.toml` / `--gate`.

## Context
RefAI's Gemini pipeline (perception → rules → reasoning → graph check) has no measured accuracy yet. PLAN.md deferred evaluation, and there is no eval code, `backend/scripts/` or `import_mvfoul.py`. The MV-Foul **test** split (720p) is now in `data/mvfoul/clips.nosync/test_720p/`: 301 actions, each with 2–4 views and expert labels. Every action can be scored against those labels.

**Goal:** a repeatable loop. Run the pipeline on a fixed set of clips, score it against the experts, look at what went wrong, change one thing (a prompt, the view count or the model), re-run and compare. A full-set gate decides when a change is good enough to keep.

**What the loop optimises (from the user):**
- label accuracy against the experts
- calibration and abstention
- ablations on views, model and cost

**Agreed setup:**
- Tiered sets: about 40 actions for development, plus a holdout of the rest of the test split.
- Results go to local files and to LangSmith.
- The user confirmed the NDA allows sending clips to Gemini.

## Key facts from exploration
- **The pipeline steps run without the DB.** These are the calls:
  - `perception.run(client, views, description) -> (PerceptionOut, usage)` (`backend/app/pipeline/perception.py:14`)
  - `load_rulebook(settings.rules_dir)`
  - `reasoning.run(client, perception, description, book) -> (ReasoningOut, usage)` (`reasoning.py:31`)
  - `runner._graph_check(reasoning, book) -> (decision, graph{warnings,fallback})` (`runner.py:88`)

  Only `runner._run` writes to SQLite. The harness calls these four directly.
- **Gemini client** (`backend/app/pipeline/gemini_client.py`):
  - Each usage record has `call`, `model`, `prompt_tokens`, `output_tokens`, `thinking_tokens`, `total_tokens` and `latency_s`.
  - The **no retries** and **no timeout on generate** (uploads time out after 180 s).
  - Temperature is the model default.
- **Views:** the runner takes `video_paths[:MAX_VIEWS]` in list order. In MV-Foul, `clip_0` is usually the main live camera and `clip_1` a slow-motion replay.
- **Enums** (`backend/app/schemas.py:16,24`): Severity is the 4 MV-Foul classes plus `Inconclusive`. ActionType is the 8 classes plus `Other`.
- **Reusable pieces:**
  - `training._compare` / `score_verdict` (`training.py:18,30`): the existing verdict score.
  - `FakeGemini` (`tests/test_api.py:103`): a fake client for tests.
  - `conftest.isolated_settings`: test settings fixture.
  - `tracing.py`: `@traceable` processors, already in use.
  - `langsmith>=0.16` is installed, so `Client` and `evaluate` are available.
- **Label quirks in the test set:**
  - `Offence` is `Between` for 15 actions.
  - Severity `2.0` (30 actions) and `4.0` (4) are borderline grades.
  - 4 actions are `Offence` with an empty severity.
  - 1 action has an empty action class.
  - 26 actions are flagged `Multiple fouls: Yes`.

## Design

### 1. Gold labels and splits — `backend/evals/mvfoul.py`, `backend/evals/splits.py`
- `load_items(annotations_path) -> list[EvalItem]`. Each `EvalItem` has:
  - `action_id`
  - `views`: list of `{path, camera_type, replay_speed}`
  - `gold_severity`: the app's enum value, or `None`
  - `gold_action`: the app's enum value, or `None`
  - `gold_offence`: bool
  - `borderline`: bool
  - `meta`: contact, multiple fouls, body part
- **Severity mapping (checked 2026-12-09 against `label2vectormerge` in the VARS repo's `VARS model/data_loader.py`):**

  | MV-Foul label | Maps to |
  |---|---|
  | `No offence` + `""` | No Offence |
  | `1.0` | Offence + No Card |
  | `3.0` | Offence + Yellow Card |
  | `5.0` | Offence + Red Card |
  | `Between`, `2.0`, `4.0`, `Offence`+`""` | **borderline**: `gold_severity=None`, `borderline=True` |

  - **Exception from VARS:** a borderline **Dive** is not skipped. It becomes Offence + No Card. In the test split this applies to the 4 Dives with `Offence` and an empty severity.
  - Clear set: 252 actions (22 / 157 / 68 / 5 across the four classes). Borderline set: 49 actions.
  - Borderline actions are left out of the accuracy metrics. They are used for the abstention metrics.
- **Action mapping:**
  - `Standing tackling` → `Standing Tackle`
  - `Tackling` → `Tackle`
  - `High leg` → `High Leg`
  - All other classes map by changing the letter case.
  - An empty action class maps to `None`.
- The same loader is reused later by the TODO's `import_mvfoul.py`.
- **`splits.py`:** a deterministic stratified pick (fixed seed) of about 40 **dev** actions.
  - It includes all 5 red cards, about 10 actions from each other severity class and about 6 borderline actions.
  - Every action type appears at least once.
  - The **holdout** is the other ~261 actions. Prompts are tuned on dev and reported on the holdout, so the reported numbers aren't inflated by tuning.
  - Output: `backend/evals/splits/{dev,holdout}.json` with action IDs only, which are safe to commit.

### 2. Runner — `backend/evals/run.py`
**CLI:**
```
cd backend && .venv/bin/python -m evals.run --split dev --views 1|2|all \
  [--model gemini-…] [--perception-prompt path] [--reasoning-prompt path] [--rule-ids L11,L12,L14] \
  [--repeats 1] [--concurrency 4] [--tag v1-baseline] [--langsmith] [--limit N]
```
**Per action:**
1. Choose the views using the view policy.
2. Call perception, then the rulebook, then reasoning, then `_graph_check`.
3. Write one JSONL row. A row holds:
   - the prediction (the full decision), the gold labels and the per-item scores
   - graph warnings and fallback, and the number of citations the guard dropped
   - the usage records, the full wall time including uploads, and any error

**Prompt overrides:** the harness patches the prompt constant in the perception and reasoning modules, so no app code changes.

**Config fingerprint:** the model, a hash of each prompt, the views, the view policy and the rule IDs. It names the run folder `data/mvfoul/evals.nosync/runs/<date>_<tag>_<hash>/`, which is already git-ignored.

**Perception cache** (`evals.nosync/cache/perception/<model>_<perception-prompt-hash>_<views>/<action>.json`):
- A change to the reasoning prompt alone re-uses the cached perception output, so it costs only cheap text calls and the reasoning step is isolated for comparison.
- `--no-cache` forces new perception calls.

**Robustness:**
- A harness-level retry wrapper (3 tries with exponential backoff) around `upload_video` and `generate`.
- A per-item timeout.
- **Resume:** actions already in `results.jsonl` are skipped.
- A thread pool with `--concurrency`.
- Errors are recorded per row and never crash the run.

**Repeats:** `--repeats k` (default 1) runs each action k times to measure how much Gemini's answers vary between runs. Use it only on the dev baseline, with `--repeats 2 --no-cache` (one extra dev run). It sets the noise floor in §7.

### 3. Metrics — `backend/evals/metrics.py`
Pure functions with no new dependencies. No confidence intervals: with ~40 dev actions, changes are judged by counting fixed vs broken actions against the noise floor (§7).

**Accuracy (clear set):**
- **Balanced accuracy** for severity and for action type, plus their mean. The mean is the SoccerNet MV-Foul leaderboard metric, so results can be compared with the VARS baselines.
- Offence vs no-offence: precision, recall and F1.
- Plain accuracy.
- Accuracy within one severity grade.
- Confusion matrices.
- The existing `training._compare` score, for comparison with the app.
- **Inconclusive** counts as wrong in the strict metrics. Separately, accuracy on answered cases only is reported together with coverage.

**Calibration and abstention:**
- ECE with 10 bins, plus a reliability table. "Correct" means the severity is exactly right.
- Risk–coverage curve and AURC, sweeping the confidence threshold.
- Accuracy at 80% coverage.
- `review_recommended` / `Inconclusive` as a detector of errors: precision and recall.
- **Borderline check:** the abstain or review rate on borderline actions vs clear actions. It should be higher on borderline ones.

**Grounding and health:**
- schema-failure and error rate
- citation-guard drop rate
- graph fallback rate

**Cost:**
- mean and p95 of tokens per call (prompt, output and thinking)
- mean and p95 latency, both Gemini time and wall time
- estimated cost from a price table at the top of the file, which the user fills in

### 4. Reports and comparison — `backend/evals/report.py`, `backend/evals/compare.py`
- **`report.md` per run:**
  - headline table
  - confusion matrices
  - calibration table
  - cost
  - the worst confusions, listing action IDs with their clip paths, the gold vs predicted labels, and the perception summary
- **Error triage:** each error is tagged as a **perception miss** or a **reasoning miss**. A perception miss means the observations say nothing about contact or ball. A reasoning miss means the observations look right but the ruling is wrong. The tag is a heuristic plus a column for manual notes. It decides which group of knobs (§6) the next iteration draws from. If knob P5 is adopted, the tag is measured against the gold fact fields instead of guessed.
- **`compare.py runA runB`:**
  - change in each metric
  - lists of **fixed** and **broken** actions, and the net count (fixed − broken), which is the keep/revert number in §7
  - a token and cost delta
- **`leaderboard.md`:** one row per run, appended automatically.

### 5. LangSmith — `backend/evals/langsmith_sync.py` (NOT BUILT YET: needs a Personal Access Token, because the current key is trace-only)
- **Datasets**, created once and idempotently: `refai-mvfoul-dev` and `refai-mvfoul-holdout`.
  - Inputs: the action ID and the local view paths, never video bytes.
  - Reference outputs: the gold labels.
  - Labels do go to LangSmith. That is consistent with the user's choice. Prompts and observations are already traced there.
- **`--langsmith`:** runs the harness's per-action function as the target of `langsmith.evaluate(..., experiment_prefix=tag, max_concurrency=…)`.
  - Row-level evaluators: severity correct, action correct, offence correct, abstained.
  - Summary evaluators: the balanced accuracies and ECE.
  - Existing `@traceable` spans nest under each example, so a failing action opens straight to its prompts.
  - Local JSONL and reports are still written. LangSmith is a mirror, not the source of truth.

### 6. Knobs: what the loop may change (PENDING REVIEW)
Only the knobs on this list may change between runs. Each has an ID, and every run's tag and log entry names the knob it changed. **Cost per trial** on the ~40 dev actions:
- **Free:** recomputed from saved results, with no API calls.
- **Cheap:** text-only reasoning calls that reuse the cached perception.
- **Expensive:** new video uploads and perception calls for every action.

**Facts behind this list (from the code and `annotations.json`):**
- Every clip is 5.0 s at 25 fps.
- `clip_0` is always the live main camera at 1.0× (301 of 301 actions).
- `clip_1` is usually a close-up replay slowed to 1.2–2.8× (279 of 301).
- 212 of the 301 actions have only 2 views.

**Perception knobs** (expensive, because video calls are re-run):

| ID | Knob | Where | Why it should move accuracy | Code change? |
|---|---|---|---|---|
| P1 | Frame sampling rate (and media resolution) | not set in `gemini_client.py` / `perception.py`, so the model default applies | Gemini samples video at 1 fps by default, so the model gets about 5 frames per view. The moment of contact can fall between two frames. Token cost grows with fps. | Small: pass per-video fps / `media_resolution` (check the current SDK docs) |
| P2 | View count and choice: 1 (live), 2, or all | harness `--views` | The replay angle often shows the contact. "All" differs from "2" on only 89 actions. | No |
| P3 | Tell the model each view's camera type and replay speed | `perception.py:23` only writes "Camera view i:" | Slow motion makes a challenge look more intense, and intensity decides the card. The annotations already hold both fields. | Small: the harness builds the contents |
| P4 | Perception prompt checklist | `prompts/perception.md` | The current list of details is generic. Make it a checklist of what the experts labelled and what decides severity: contact, body part, attempt to play the ball, ball touched, studs, speed, point of contact. | No (prompt override) |
| P5 | Structured fact fields in `PerceptionOut` | `schemas.py:80` | Fields such as `contact`, `body_part`, `tried_to_play_ball` and `touched_ball` force the model to commit to facts. They can also be scored against the gold `Bodypart`, `Try to play` and `Touch ball` fields (filled for 99%, 60% and 60% of actions), which makes the §4 triage measured. | Yes (app schema) |
| P6 | 720p vs 224p input | file choice | Gemini scales every frame to a fixed token budget, so the file's resolution barely changes token cost. Only upload size and time change, and maybe how much detail survives. Today the app's sample and upload clips are 224p (398×224) while the eval set is 720p, so this measures whether that difference matters. Needs the 224p download. | No |

**Model knobs** (expensive, because they affect both calls):

| ID | Knob | Where | Notes | Code change? |
|---|---|---|---|---|
| M1 | Model | `GEMINI_MODEL` | One setting covers both calls. A separate model per stage needs a small change. | No |
| M2 | Thinking level / budget | not set in `GenerateContentConfig` | Probably matters most for reasoning. Cost shows up as `thinking_tokens`. | Small |

**Reasoning knobs** (cheap, because perception comes from the cache):

| ID | Knob | Where | Why it should move accuracy | Code change? |
|---|---|---|---|---|
| R1 | Severity rubric | `prompts/reasoning.md:6` | The prompt names the 4 labels but never maps them to the Law's tests. Add the mapping: careless → No Card, reckless → Yellow, excessive force or endangering safety → Red, plus the no-offence conditions. Expected to be the biggest gain in severity accuracy. | No |
| R2 | Action-type definitions | `prompts/reasoning.md:8` | The prompt gives 9 bare names. MV-Foul's distinctions, such as Standing Tackle vs Tackle vs Challenge and Pushing vs Holding, are dataset conventions. Add one line per class. | No |
| R3 | Abstention policy | `prompts/reasoning.md:7,12` | Says when to answer `Inconclusive`, and sets the `review_recommended` rule (confidence < 0.7). Strict accuracy and coverage trade off directly here. | No |
| R4 | Decide after reasoning | `ReasoningOut` / `Decision` field order (`schemas.py:92,125`) | The label (`severity`, the first field) comes out before any written reasoning. Either put the graph first or add an `analysis` field before `severity`. Matters less when M2 thinking is on. | Yes (app schema) |
| R5 | Law text in the prompt | `RULE_IDS` (default `L11,L12,L14`, about 37 KB) | Offside (L11) and penalty kicks (L14) say nothing about severity or action type. Try L12 only. | No |
| R6 | Few-shot examples | `prompts/reasoning.md` | Must come from the MV-Foul train or valid split, which is not downloaded. Examples taken from the test split would leak into the scores. | No, but needs data |

**Offline knob** (free):

| ID | Knob | Notes |
|---|---|---|
| F1 | Confidence threshold for abstaining | Swept over saved confidences (the risk–coverage curve in §3). The chosen value feeds R3. |

**Left out, because they can't change the labels or aren't worth varying:**
- `_graph_check` and `graph.py` only change citations and the graph; `severity` and `action_type` pass through unchanged.
- `restart`, `explanation`, upload limits and tracing don't affect the labels.
- Temperature: Google advises against lowering it for Gemini 3+. It changes run-to-run noise, not accuracy.
- Referee description: MV-Foul has none, so the eval always sends an empty one. The numbers therefore describe the no-description case.

### 7. The loop itself (written up in `backend/evals/README.md`)
1. **Step 0 (done 2026-12-09):** label mapping confirmed against VARS. Splits generated: dev has 43 actions (37 clear + 6 borderline), holdout has 258.
2. **Baseline (dev):** run it with `--repeats 2 --no-cache`. The **noise floor N** is the number of clear dev actions whose severity or action label differs between the two runs. Then make one holdout run (about 261 actions) as the starting reference.
3. **One iteration = one knob from §6.** Before running, write a row in `evals.nosync/loop_log.md` with these fields:

   | Field | Example |
   |---|---|
   | knob ID | R1 |
   | error bucket targeted (from the triage) | "reasoning miss: Yellow called No Card" |
   | the exact change | the diff or the setting value |
   | prediction | "fixes 3–5 of the 7 Yellow→No Card errors" |
   | result | net fixed − broken |
   | decision | keep or revert |

   No change goes in without a row, and each row changes one knob.
4. **Which knob comes next:**
   - **Starting order:**
     1. Baseline on the current defaults (all views, default model).
     2. One model screen (M1): a single dev run on the stronger model. Switch models only if the gap is far above N, because prompts are tuned for one model.
     3. R1 → R2 → R5: cheap, and they fill obvious gaps in the prompt.
     4. P1 → P3 → P2: frame sampling first, because about 5 frames per view caps what any prompt can see.
     5. P4, P5, R3, R4, M2, P6 as the triage points to them.
   - After the starting order, look at the current best run's triage. If most errors are reasoning misses, take the next untried **R** knob. If most are perception misses, take the next untried **P** knob.
   - Work through the R knobs first, because they are cheap and reuse cached perception. After any P or M change is kept, re-check the R knobs, since better observations can change the best wording.
5. **Keep or revert:** keep a change if, on the clear dev actions, net fixed − broken > N and the schema or error rate did not rise. Otherwise revert it and mark the knob tried.
6. **Stop:** stop iterating when every approved knob is tried, when 3 knobs in a row fail the keep rule, or when the API budget runs out. Then run the gate.
7. **Gate (verification) before promoting a change to app defaults**, using a holdout run:
   - schema and error rate ≤ 2%
   - leaderboard metric no worse than the reference holdout run's score minus 2 points (about 5 of 261 actions)
   - red-card recall reported (only 5 red cards, so flagged as low-n)
   - `Inconclusive` rate on clear actions ≤ 15%
   - borderline abstain rate > clear abstain rate

   The thresholds live in `evals/gates.toml`. `--gate` exits non-zero on failure.

## Files
**New:**
- `backend/evals/`: `__init__.py`, `mvfoul.py`, `splits.py`, `run.py`, `metrics.py`, `report.py`, `compare.py`, `langsmith_sync.py`, `gates.toml`, `README.md`
- `backend/evals/splits/{dev,holdout}.json`
- `backend/tests/test_evals.py` and `backend/tests/fixtures/mvfoul/annotations.json`: a tiny synthetic fixture, no NDA data

**Changed:**
- No app code changes are planned for the harness itself. Some §6 knobs (P1, P3, P5, R4, M2) need small app changes; each one is made only if that knob is approved and kept.
- One small optional edit: TODO.md adds an "Eval loop" item. Coordinate with the other session, which is working in the frontend.

**Outputs** go under `data/mvfoul/evals.nosync/`, which `data/mvfoul/*` in `.gitignore` already ignores.

## Verification
- **`pytest`** (`backend/.venv/bin/python -m pytest -q`) covers:
  - the label mapping on fixture annotations, including borderline, empty and `Between` cases
  - split determinism and stratification
  - each metric against hand-computed values (balanced accuracy, ECE, AURC, fixed/broken counts)
  - an end-to-end run on the fixture with `FakeGemini`, checking JSONL rows, resume, the perception cache hit on a reasoning-only change, and report generation
  - LangSmith left disabled, as conftest already does
- **Smoke test on real clips:**
  1. `python -m evals.run --split dev --limit 3 --tag smoke`, with the real key.
  2. Check the 3 rows, `report.md`, token counts and wall time.
  3. Repeat with `--langsmith` and confirm the experiment appears with traces nested under it.
- **Then:** the full dev baseline with `--repeats 2 --no-cache`, then one holdout run, then confirm `compare.py` and `--gate` on two dev runs.
