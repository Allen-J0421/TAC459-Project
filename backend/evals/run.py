"""Run the RefAI pipeline over MV-Foul actions and score it against the expert labels.

    cd backend
    .venv/bin/python -m evals.run --split dev --limit 3 --tag smoke          # smoke test (real Gemini)
    .venv/bin/python -m evals.run --split dev --tag baseline --repeats 2 --no-cache
    .venv/bin/python -m evals.run --split dev --tag r1-rubric --reasoning-prompt my_reasoning.md
    .venv/bin/python -m evals.run --split dev --tag dry --mock               # no API calls

Calls the app's pipeline steps directly (perception -> rules -> reasoning -> graph check); no DB.
Outputs go to data/mvfoul/evals.nosync/runs/<date>_<tag>_<hash>/ (results.jsonl, config.json,
summary.json, report.md). Re-running the same command resumes: finished actions are skipped.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from langsmith import traceable, tracing_context

from app.config import settings
from app.pipeline import perception as perception_mod
from app.pipeline import reasoning as reasoning_mod
from app.pipeline import runner
from app.rules_loader import RuleBook, load_rulebook
from app.schemas import PerceptionOut

from . import metrics, report
from .mvfoul import DEFAULT_ANNOTATIONS, WORKSPACE, EvalItem, load_items
from .splits import load_split

log = logging.getLogger("refai.evals")
EVALS_DIR = WORKSPACE / "data" / "mvfoul" / "evals.nosync"


# ---------- Gemini client with retries ----------

class RetryingClient:
    """Wraps GeminiClient (or a fake): retries upload_video and generate with exponential backoff."""

    def __init__(self, inner, tries: int = 3, base_delay_s: float = 4.0):
        self.inner, self.tries, self.base_delay_s = inner, tries, base_delay_s

    def _retry(self, fn, what: str):
        for attempt in range(1, self.tries + 1):
            try:
                return fn()
            except Exception as exc:  # network errors, 429/5xx, schema mismatches: all worth another try
                if attempt == self.tries:
                    raise
                delay = self.base_delay_s * 2 ** (attempt - 1)
                log.warning("%s failed (%s: %s); retry %d/%d in %.0fs", what, type(exc).__name__,
                            str(exc)[:200], attempt, self.tries - 1, delay)
                time.sleep(delay)

    def upload_video(self, path):
        return self._retry(lambda: self.inner.upload_video(path), f"upload {Path(path).name}")

    def delete_file(self, f):
        return self.inner.delete_file(f)

    def generate(self, **kwargs):
        return self._retry(lambda: self.inner.generate(**kwargs), f"generate {kwargs.get('call')}")


def make_gemini_client(timeout_s: float):
    from google.genai import types

    from app.gemini_client import GeminiClient

    client = GeminiClient()
    # per-request timeout (the app's client has none on generate)
    client.client = client._genai.Client(api_key=settings.gemini_api_key,
                                         http_options=types.HttpOptions(timeout=int(timeout_s * 1000)))
    return client


# ---------- config ----------

def _hash(text: str, n: int = 8) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:n]


@dataclass
class Ctx:
    client: object
    book: RuleBook
    views: str
    use_cache: bool
    cache_dir: Path | None
    results_path: Path
    tag: str
    ls_project: str
    trace: bool
    lock: threading.Lock


def select_views(item: EvalItem, views: str) -> list[dict]:
    if views == "all":
        return item.views
    return item.views[:int(views)]


def fingerprint(args, model: str) -> dict:
    return {
        "model": model,
        "perception_prompt": _hash(perception_mod.PROMPT),
        "reasoning_prompt": _hash(reasoning_mod.PROMPT),
        "views": args.views,
        "rule_ids": list(settings.rule_ids),
        "split": args.split,
        "mock": args.mock,
    } | ({"fps": settings.video_fps} if settings.video_fps else {})  # key only when set: keeps older run hashes


def find_or_make_run_dir(tag: str, config_hash: str, fresh: bool) -> Path:
    runs = EVALS_DIR / "runs"
    existing = sorted(runs.glob(f"*_{tag}_{config_hash}")) if runs.exists() else []
    if existing and not fresh:
        return existing[-1]
    d = runs / f"{date.today().isoformat()}_{tag}_{config_hash}"
    if d.exists():  # --fresh on the same day
        d = runs / f"{d.name}_{int(time.time())}"
    d.mkdir(parents=True, exist_ok=True)
    return d


def load_rows(results_path: Path) -> list[dict]:
    """Latest row per (action, repeat): a resumed retry replaces an earlier error row."""
    if not results_path.exists():
        return []
    latest: dict[tuple[str, int], dict] = {}
    for line in results_path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            latest[(r["action_id"], r.get("repeat", 0))] = r
    return list(latest.values())


# ---------- one action ----------

def _trace_inputs(inputs: dict) -> dict:
    item = inputs["item"]
    return {"action_id": item.action_id, "repeat": inputs["repeat"],
            "gold": {"severity": item.gold_severity, "action": item.gold_action, "borderline": item.borderline}}


def _trace_outputs(row: dict) -> dict:
    return {"pred": row.get("pred") and {k: row["pred"][k] for k in ("severity", "action_type", "confidence")},
            "scores": row.get("scores"), "error": row.get("error")}


@traceable(name="refai.eval_action", process_inputs=_trace_inputs, process_outputs=_trace_outputs)
def eval_action(item: EvalItem, repeat: int, ctx: Ctx) -> dict:
    t0 = time.time()
    views = select_views(item, ctx.views)
    gold = {"severity": item.gold_severity, "action": item.gold_action,
            "offence": item.gold_offence, "borderline": item.borderline}
    row: dict = {"action_id": item.action_id, "repeat": repeat, "views": [v["path"] for v in views],
                 "gold": gold, "pred": None, "perception": None, "usage": [], "error": None}
    try:
        cache_file = ctx.cache_dir / f"{item.action_id}.json" if ctx.cache_dir else None
        if ctx.use_cache and cache_file and cache_file.exists():
            cached = json.loads(cache_file.read_text(encoding="utf-8"))
            perception = PerceptionOut.model_validate(cached["perception"])
            row["perception_cached"] = True
        else:
            perception, u = perception_mod.run(ctx.client, [v["path"] for v in views], "")
            row["usage"].append(u)
            row["perception_cached"] = False
            if cache_file:
                cache_file.parent.mkdir(parents=True, exist_ok=True)
                cache_file.write_text(json.dumps({"perception": perception.model_dump(mode="json"), "usage": u}),
                                      encoding="utf-8")
        row["perception"] = perception.model_dump(mode="json")

        reasoning, u = reasoning_mod.run(ctx.client, perception, "", ctx.book)
        row["usage"].append(u)
        decision, graph = runner._graph_check(reasoning, ctx.book)
        row["pred"] = decision
        row["graph"] = {"warnings": graph["warnings"], "fallback": graph["fallback"]}
        row["citations_dropped"] = sum(1 for w in graph["warnings"]
                                       if (w.startswith("Citation") and "shown at Law level" not in w)
                                       or w.startswith("Dropped rule node"))
    except Exception as exc:  # recorded per row; never stops the run
        log.exception("action %s failed", item.action_id)
        row["error"] = f"{type(exc).__name__}: {exc}"[:500]
    row["scores"] = metrics.score_row(gold, row["pred"])
    row["wall_s"] = round(time.time() - t0, 2)
    return row


def _run_one(item: EvalItem, repeat: int, ctx: Ctx) -> dict:
    with tracing_context(project_name=ctx.ls_project, enabled=None if ctx.trace else False,
                         tags=["refai-eval", ctx.tag], metadata={"eval_tag": ctx.tag, "action_id": item.action_id}):
        row = eval_action(item, repeat, ctx)
    with ctx.lock:
        with ctx.results_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")
    return row


# ---------- main ----------

def run_eval(args, client=None) -> Path:
    """Run (or resume) one eval. `client` overrides the Gemini client (tests pass a fake)."""
    if args.perception_prompt:
        perception_mod.PROMPT = Path(args.perception_prompt).read_text(encoding="utf-8")
    if args.reasoning_prompt:
        reasoning_mod.PROMPT = Path(args.reasoning_prompt).read_text(encoding="utf-8")
    if args.rule_ids:
        settings.rule_ids = [s.strip() for s in args.rule_ids.split(",") if s.strip()]
    if args.model:
        settings.gemini_model = args.model
    if args.fps:
        settings.video_fps = args.fps
    model = "mock" if args.mock else settings.gemini_model

    config = fingerprint(args, model)
    config_hash = _hash(json.dumps(config, sort_keys=True), 6)
    run_dir = find_or_make_run_dir(args.tag, config_hash, args.fresh)
    results_path = run_dir / "results.jsonl"
    (run_dir / "config.json").write_text(json.dumps(
        {**config, "tag": args.tag, "hash": config_hash, "annotations": str(args.annotations),
         "perception_prompt_path": args.perception_prompt, "reasoning_prompt_path": args.reasoning_prompt,
         "perception_prompt_text": perception_mod.PROMPT, "reasoning_prompt_text": reasoning_mod.PROMPT},
        indent=1), encoding="utf-8")

    items_by_id = {i.action_id: i for i in load_items(args.annotations)}
    ids = load_split(args.split) if args.split in ("dev", "holdout") else sorted(items_by_id, key=int)
    if args.ids:
        ids = [s.strip() for s in args.ids.split(",") if s.strip()]
    if args.limit:
        ids = ids[:args.limit]
    items = [items_by_id[a] for a in ids]

    if client is None:
        client = None if args.mock else make_gemini_client(args.timeout)
    if client is not None:
        client = RetryingClient(client)
    cache_dir = None
    if not args.mock:
        fps = f"_fps{settings.video_fps:g}" if settings.video_fps else ""
        cache_dir = EVALS_DIR / "cache" / "perception" / f"{model}_{config['perception_prompt']}_v{args.views}{fps}"
    ctx = Ctx(client=client, book=load_rulebook(settings.rules_dir), views=args.views,
              use_cache=not args.no_cache, cache_dir=cache_dir, results_path=results_path, tag=args.tag,
              ls_project=args.ls_project, trace=not args.no_trace, lock=threading.Lock())

    print(f"run dir: {run_dir}")
    print(f"model={model} views={args.views} rules={settings.rule_ids} actions={len(items)} repeats={args.repeats}")
    for repeat in range(args.repeats):  # repeats in sequence so a repeat can reuse the cache written before it
        done = {r["action_id"] for r in load_rows(results_path) if r.get("repeat", 0) == repeat and not r.get("error")}
        todo = [i for i in items if i.action_id not in done]
        if done:
            print(f"repeat {repeat}: {len(done)} already done, {len(todo)} to run")
        with ThreadPoolExecutor(max_workers=max(1, args.concurrency)) as pool:
            futures = [pool.submit(_run_one, item, repeat, ctx) for item in todo]
            for n, fut in enumerate(futures, start=1):
                row = fut.result()
                pred = row["pred"] or {}
                status = "ERROR " + row["error"][:80] if row["error"] else (
                    f"sev={'ok ' if row['scores']['severity_correct'] else 'X  ' if row['gold']['severity'] else '-  '}"
                    f"act={'ok' if row['scores']['action_correct'] else 'X ' if row['gold']['action'] else '- '} "
                    f"pred={pred.get('severity')} / {pred.get('action_type')} "
                    f"gold={row['gold']['severity']} / {row['gold']['action']}")
                print(f"[r{repeat} {n}/{len(todo)}] action_{row['action_id']} {row['wall_s']:.0f}s {status}")

    rows = [r for r in load_rows(results_path) if r["action_id"] in set(ids)]
    summary = metrics.summarize(rows)
    (run_dir / "summary.json").write_text(json.dumps(summary, indent=1, default=dict), encoding="utf-8")
    report.write_report(run_dir, rows, summary, config | {"tag": args.tag, "hash": config_hash})
    report.update_leaderboard(EVALS_DIR, run_dir, summary, config)
    acc = summary["accuracy"]
    print(f"\nleaderboard={report.pct(acc['leaderboard'])} severity_BA={report.pct(acc['severity_balanced'])} "
          f"action_BA={report.pct(acc['action_balanced'])} errors={report.pct(summary['health']['error_rate'])}")
    print(f"report: {run_dir / 'report.md'}")
    return run_dir


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m evals.run", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--split", default="dev", help="dev | holdout | all")
    p.add_argument("--ids", help="comma-separated action IDs (overrides --split)")
    p.add_argument("--limit", type=int, help="only the first N actions of the split")
    p.add_argument("--tag", default="run", help="short name for this run, e.g. baseline or r1-rubric")
    p.add_argument("--views", default="all", help="1 | 2 | all (in annotation order; view 0 is the live camera)")
    p.add_argument("--model", help="Gemini model (default: GEMINI_MODEL from .env)")
    p.add_argument("--fps", type=float, help="frames per second Gemini samples per video (default: VIDEO_FPS or 1)")
    p.add_argument("--perception-prompt", help="path to a replacement perception prompt")
    p.add_argument("--reasoning-prompt", help="path to a replacement reasoning prompt")
    p.add_argument("--rule-ids", help="comma-separated Law IDs sent to reasoning, e.g. L12 (default: RULE_IDS)")
    p.add_argument("--repeats", type=int, default=1, help="run each action k times (noise floor)")
    p.add_argument("--no-cache", action="store_true", help="always call perception (don't reuse cached output)")
    p.add_argument("--concurrency", type=int, default=4)
    p.add_argument("--timeout", type=float, default=300, help="seconds per Gemini request")
    p.add_argument("--fresh", action="store_true", help="start a new run dir instead of resuming")
    p.add_argument("--mock", action="store_true", help="canned pipeline output, no API calls (harness check)")
    p.add_argument("--no-trace", action="store_true", help="don't send traces to LangSmith")
    p.add_argument("--ls-project", default="refai-evals", help="LangSmith project for eval traces")
    p.add_argument("--annotations", default=str(DEFAULT_ANNOTATIONS))
    return p


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    run_eval(build_parser().parse_args(argv))


if __name__ == "__main__":
    main()
