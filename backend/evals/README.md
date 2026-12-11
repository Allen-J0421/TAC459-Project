# RefAI eval harness (SoccerNet MV-Foul)

This harness scores the Gemini pipeline (perception → rules → reasoning → graph check) against the MV-Foul
expert labels. The design and the loop rules are in [`EVAL_PLAN.md`](../../EVAL_PLAN.md): §6 lists the knobs
and §7 the loop.

All commands run from `backend/`.

## One-time setup
```bash
.venv/bin/python -m evals.splits      # writes evals/splits/{dev,holdout}.json (43 / 258 action IDs)
```
- The splits are already committed. Re-running gives the same IDs (seed 459).
- The clips must be at `data/mvfoul/clips.nosync/test_720p/` (see `data/mvfoul/README.md`).

## Run
```bash
.venv/bin/python -m evals.run --split dev --tag baseline --repeats 2 --no-cache   # baseline + noise floor
.venv/bin/python -m evals.run --split dev --tag r1-rubric --reasoning-prompt ../prompts_try/reasoning_r1.md
.venv/bin/python -m evals.run --split dev --tag r5-l12 --rule-ids L12
.venv/bin/python -m evals.run --split dev --tag p2-1view --views 1
.venv/bin/python -m evals.run --split holdout --tag baseline                       # gate run
.venv/bin/python -m evals.run --split dev --tag dry --mock --no-trace             # harness check, no API calls
```

| flag | meaning |
|---|---|
| `--tag` | Name of the run. Use the knob ID from EVAL_PLAN §6, for example `r1-rubric`. |
| `--views 1\|2\|all` | Camera views in annotation order. View 0 is always the live main camera. Default `all`, as in the app. |
| `--perception-prompt`, `--reasoning-prompt` | Replacement prompt files. The app's prompts are not touched. |
| `--rule-ids` | Laws pasted into the reasoning call (default `RULE_IDS`). |
| `--model` | Gemini model for both calls (default `GEMINI_MODEL`). |
| `--repeats k` | Runs each action k times. Use it only on the baseline, which gives the noise floor. |
| `--no-cache` | Always calls perception. Otherwise a reasoning-only change reuses the cached perception output, which makes it cheap. |
| `--limit N`, `--ids 1,2,3` | Runs only part of the split. |
| `--concurrency` | Parallel actions (default 4). |
| `--fresh` | Starts a new run dir instead of resuming. |
| `--no-trace`, `--ls-project` | LangSmith tracing (default project `refai-evals`). |

**Resume:** re-running the exact same command continues in the same run dir. Finished actions are skipped, and
actions that errored are retried.

## Read the results
Results go to `data/mvfoul/evals.nosync/`, which is git-ignored because the data is under NDA.

| file | contents |
|---|---|
| `runs/<date>_<tag>_<hash>/report.md` | headline metrics, confusion matrices, calibration, cost, and the wrong actions with a triage tag (perception miss or reasoning miss) |
| `runs/.../results.jsonl` | one row per action and repeat: prediction, gold labels, scores, perception output, usage, errors |
| `runs/.../config.json` | model, views, rules and the full prompt text used |
| `leaderboard.md` | one row per run |
| `cache/perception/` | cached perception outputs, keyed by model, perception-prompt hash and views |

Compare a candidate run against the current best. The output gives metric deltas, the fixed and broken
actions, and the keep/revert verdict against the noise floor:
```bash
.venv/bin/python -m evals.compare ../data/mvfoul/evals.nosync/runs/<best> ../data/mvfoul/evals.nosync/runs/<candidate>
```

Rebuild a report after editing `metrics.py`:
```bash
.venv/bin/python -m evals.report ../data/mvfoul/evals.nosync/runs/<run>
```

**Cost:** fill in `PRICES` in `evals/metrics.py` (USD per 1M tokens) to get dollar estimates in reports.

## Labels (checked against the VARS loader)
| MV-Foul label | Gold label |
|---|---|
| `No offence` | No Offence |
| `Offence` + `1.0` / `3.0` / `5.0` | No Card / Yellow / Red |
| `Between`, `2.0`, `4.0`, or `Offence` with an empty severity | borderline: left out of accuracy, used for the abstention metrics |
| a borderline **Dive** | Offence + No Card, the same rule as VARS (in the test split: 4 Dives with an empty severity) |

Test split: 252 clear actions (22 / 157 / 68 / 5) and 49 borderline.
