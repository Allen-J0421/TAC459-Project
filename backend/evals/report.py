"""report.md per run, the error triage, and the leaderboard (one row per run).

    .venv/bin/python -m evals.report <run_dir>        # rebuild a run's report from results.jsonl
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from app.schemas import ActionType

from . import metrics

# Heuristic triage. A wrong answer is a "perception miss" when the observations never describe the
# contact (or say it can't be seen); otherwise a "reasoning miss" (facts look present, ruling is wrong).
CONTACT_WORDS = ("contact", "touch", "kick", "studs", "boot", "foot", "feet", "ankle", "shin", "knee", "trip",
                 "collid", "clip", "strike", "struck", "hit", "push", "pull", "hold", "grab", "elbow", "arm",
                 "shoulder", "tackle", "lunge", "slide")
UNSEEN_WORDS = ("not visible", "cannot see", "can't see", "cannot be seen", "occluded", "obscured", "hidden",
                "out of frame", "not clear whether", "unclear whether")


def pct(x) -> str:
    return "–" if x is None else f"{100 * x:.1f}%"


def num(x, digits: int = 0) -> str:
    return "–" if x is None else f"{x:,.{digits}f}"


def triage(row: dict) -> str:
    if row.get("error"):
        return "error"
    p = row.get("perception") or {}
    text = " ".join([p.get("summary", ""), p.get("limitations", "")] +
                    [o.get("description", "") for o in p.get("observations", [])]).lower()
    if not p.get("incident_detected", True) or p.get("footage_quality") == "poor":
        return "perception"
    if not any(w in text for w in CONTACT_WORDS) or any(w in text for w in UNSEEN_WORDS):
        return "perception"
    return "reasoning"


def _matrix(title: str, m: dict, labels: list[str]) -> list[str]:
    cols = labels + sorted({p for row in m.values() for p in row} - set(labels))
    out = [f"**{title}** (rows = expert, columns = RefAI)", "",
           "| expert \\ RefAI | " + " | ".join(cols) + " |", "|---|" + "---|" * len(cols)]
    for gold in [g for g in labels if g in m] + sorted(set(m) - set(labels)):
        out.append(f"| {gold} | " + " | ".join(str(m[gold].get(c, 0) or "·") for c in cols) + " |")
    return out + [""]


def write_report(run_dir: Path, rows: list[dict], summary: dict, config: dict) -> Path:
    acc, cal, health, cost = summary["accuracy"], summary["calibration"], summary["health"], summary["cost"]
    L: list[str] = [f"# Eval run `{run_dir.name}`", ""]
    L += [f"- **Config:** model `{config['model']}`, views `{config['views']}`, rules `{','.join(config['rule_ids'])}`, "
          f"perception prompt `{config['perception_prompt']}`, reasoning prompt `{config['reasoning_prompt']}`, split `{config['split']}`",
          f"- **Actions:** {summary['n_actions']} ({summary['n_clear']} clear, {summary['n_borderline']} borderline); rows incl. repeats: {summary['n_rows']}",
          ""]

    L += ["## Headline", "", "| metric | value |", "|---|---|",
          f"| **Leaderboard** (mean of severity and action balanced accuracy) | **{pct(acc['leaderboard'])}** |",
          f"| Severity balanced accuracy | {pct(acc['severity_balanced'])} |",
          f"| Action balanced accuracy | {pct(acc['action_balanced'])} |",
          f"| Severity accuracy (Inconclusive = wrong) | {pct(acc['severity_acc'])} |",
          f"| Action accuracy | {pct(acc['action_acc'])} |",
          f"| Severity within one grade | {pct(acc['within_one_grade'])} |",
          f"| Offence F1 / precision / recall | {pct(acc['offence']['f1'])} / {pct(acc['offence']['precision'])} / {pct(acc['offence']['recall'])} |",
          f"| Answered-only severity accuracy · coverage | {pct(acc['answered_severity_acc'])} · {pct(acc['coverage'])} |",
          f"| Red-card recall (n={acc['n_red']}, low n) | {pct(acc['red_card_recall'])} |",
          f"| App score (`training._compare`, 0–100) | {num(acc['mean_points'], 1)} |", ""]

    noise = summary.get("noise")
    if noise:
        L += [f"**Noise floor:** {noise['flipped']} of {noise['actions_repeated']} repeated actions changed their "
              f"severity or action answer between repeats ({', '.join(noise['flipped_ids']) or 'none'}). "
              "A later change must fix more than this many actions (net) to count.", ""]

    L += ["## Confusion", ""]
    L += _matrix("Severity", summary["confusion"]["severity"], metrics.SEVERITIES)
    L += _matrix("Action type", summary["confusion"]["action"], [a.value for a in ActionType if a != ActionType.OTHER])

    L += ["## Calibration and abstention", "", "| metric | value |", "|---|---|",
          f"| ECE (10 bins; correct = exact severity) | {num(cal['ece'], 3)} |",
          f"| AURC (lower is better) | {num(cal['aurc'], 3)} |",
          f"| Accuracy at 80% coverage | {pct(cal['acc_at_80_coverage'])} |",
          f"| Review/Inconclusive as error detector: precision · recall | {pct(cal['flag_precision'])} · {pct(cal['flag_recall'])} |",
          f"| Inconclusive rate, clear actions | {pct(cal['inconclusive_rate_clear'])} |",
          f"| Flag rate: borderline vs clear (should be higher) | {pct(cal['flag_rate_borderline'])} vs {pct(cal['flag_rate_clear'])} |", ""]
    if cal["reliability"]:
        L += ["| confidence bin | n | mean confidence | accuracy |", "|---|---|---|---|"]
        L += [f"| {b['bin']} | {b['n']} | {pct(b['confidence'])} | {pct(b['accuracy'])} |" for b in cal["reliability"]]
        L += [""]

    L += ["## Health", "", "| metric | value |", "|---|---|",
          f"| Errors (incl. schema) | {pct(health['error_rate'])} |",
          f"| Schema failures | {pct(health['schema_failure_rate'])} |",
          f"| Actions with a dropped citation | {pct(health['citation_drop_rate'])} |",
          f"| Graph fallback | {pct(health['graph_fallback_rate'])} |",
          f"| Perception cache hits | {health['perception_cache_hits']} |", ""]

    L += ["## Cost", "", "| call | calls | prompt tok (mean / p95) | output tok | thinking tok | latency s |",
          "|---|---|---|---|---|---|"]
    for call, c in cost["by_call"].items():
        L.append(f"| {call} | {c['calls']} | {num(c['prompt_tokens']['mean'])} / {num(c['prompt_tokens']['p95'])} | "
                 f"{num(c['output_tokens']['mean'])} | {num(c['thinking_tokens']['mean'])} | "
                 f"{num(c['latency_s']['mean'], 1)} / {num(c['latency_s']['p95'], 1)} |")
    L += ["", f"- Tokens per action (mean): {num(cost['tokens_per_action'])}",
          f"- Wall time per action incl. uploads (mean / p95): {num(cost['wall_s']['mean'], 1)} s / {num(cost['wall_s']['p95'], 1)} s",
          f"- Estimated cost: {'$' + num(cost['usd_total'], 4) if cost['usd_total'] is not None else 'fill in PRICES in evals/metrics.py'}",
          ""]

    # errors, worst first (severity grade distance), with triage
    first = metrics.first_repeat(rows)
    wrong = [r for r in first if r.get("error") or r["scores"]["severity_correct"] is False
             or r["scores"]["action_correct"] is False]

    def distance(r):
        p, g = (r["pred"] or {}).get("severity"), r["gold"]["severity"]
        if p in metrics.GRADE and g in metrics.GRADE:
            return abs(metrics.GRADE[p] - metrics.GRADE[g])
        return 9 if r.get("error") else 5

    wrong.sort(key=lambda r: (-distance(r), int(r["action_id"])))
    tags = [triage(r) for r in wrong]
    L += ["## Errors and triage", "",
          f"{len(wrong)} wrong actions: {tags.count('perception')} perception misses, "
          f"{tags.count('reasoning')} reasoning misses, {tags.count('error')} pipeline errors. "
          "The tag is a heuristic; correct it in the notes column.", "",
          "| action | expert | RefAI (conf) | triage | perception summary | clips | notes |",
          "|---|---|---|---|---|---|---|"]
    for r, tag in zip(wrong, tags):
        p = r["pred"] or {}
        pred_txt = f"{p.get('severity')} · {p.get('action_type')} ({num(p.get('confidence'), 2)})" if p else r["error"][:80]
        summary_txt = ((r.get("perception") or {}).get("summary") or "").replace("|", "/").replace("\n", " ")[:220]
        clips = ", ".join(f"`{Path(v).parent.name}/{Path(v).name}`" for v in r["views"])
        L.append(f"| {r['action_id']} | {r['gold']['severity'] or 'borderline'} · {r['gold']['action']} | {pred_txt} | "
                 f"{tag} | {summary_txt} | {clips} | |")
    L.append("")

    path = run_dir / "report.md"
    path.write_text("\n".join(L), encoding="utf-8")
    return path


def update_leaderboard(evals_dir: Path, run_dir: Path, summary: dict, config: dict) -> Path:
    """leaderboard.json keyed by run name (a resumed run replaces its row); leaderboard.md is rebuilt from it."""
    data_path = evals_dir / "leaderboard.json"
    board = json.loads(data_path.read_text(encoding="utf-8")) if data_path.exists() else {}
    acc, cal = summary["accuracy"], summary["calibration"]
    board[run_dir.name] = {
        "split": config["split"], "model": config["model"], "views": config["views"],
        "rules": ",".join(config["rule_ids"]), "n": summary["n_actions"],
        "leaderboard": acc["leaderboard"], "sev_ba": acc["severity_balanced"], "act_ba": acc["action_balanced"],
        "sev_acc": acc["severity_acc"], "coverage": acc["coverage"], "ece": cal["ece"],
        "errors": summary["health"]["error_rate"], "tokens": summary["cost"]["tokens_per_action"],
        "usd": summary["cost"]["usd_total"],
    }
    data_path.write_text(json.dumps(board, indent=1), encoding="utf-8")
    L = ["# Leaderboard", "", "| run | split | model | views | rules | n | **leaderboard** | sev BA | act BA | sev acc | "
         "coverage | ECE | errors | tokens/action | $ |", "|---|" * 1 + "---|" * 14]
    for name in sorted(board):
        b = board[name]
        L.append(f"| {name} | {b['split']} | {b['model']} | {b['views']} | {b['rules']} | {b['n']} | **{pct(b['leaderboard'])}** | "
                 f"{pct(b['sev_ba'])} | {pct(b['act_ba'])} | {pct(b['sev_acc'])} | {pct(b['coverage'])} | {num(b['ece'], 3)} | "
                 f"{pct(b['errors'])} | {num(b['tokens'])} | {num(b['usd'], 3)} |")
    out = evals_dir / "leaderboard.md"
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    return out


def main() -> None:
    from .run import EVALS_DIR, load_rows

    run_dir = Path(sys.argv[1])
    config = json.loads((run_dir / "config.json").read_text(encoding="utf-8"))
    rows = load_rows(run_dir / "results.jsonl")
    summary = metrics.summarize(rows)
    (run_dir / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(write_report(run_dir, rows, summary, config))
    update_leaderboard(EVALS_DIR, run_dir, summary, config)


if __name__ == "__main__":
    main()
