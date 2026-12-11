"""Compare two runs on the actions they share, averaging over repeats.

    .venv/bin/python -m evals.compare <baseline_run_dir> <candidate_run_dir>

- Headline metrics: computed per repeat, then averaged (and the per-repeat spread shown).
- Per action: correctness averaged over that run's repeats (0, 0.5, 1 with 2 repeats).
  improved / worsened = actions whose average went up / down; net = sum of the changes.
- Sign test: one-sided binomial p that improved >= observed if changes were coin flips.
  Keep rule (EVAL_PLAN.md §7, as used in the loop): primary metric up, sign-test p < 0.10,
  and the other output not significantly worse.
Writes compare_vs_<baseline>.md into the candidate's run dir and prints it.
"""
from __future__ import annotations

import math
import sys
from collections import defaultdict
from pathlib import Path

from . import metrics
from .report import num, pct
from .run import load_rows

HEADLINE = [("leaderboard", "Leaderboard"), ("severity_balanced", "Severity balanced acc"),
            ("action_balanced", "Action balanced acc"), ("severity_acc", "Severity acc"),
            ("action_acc", "Action acc"), ("coverage", "Coverage")]


def by_repeat(rows: list[dict]) -> list[list[dict]]:
    groups: dict[int, list[dict]] = defaultdict(list)
    for r in rows:
        groups[r.get("repeat", 0)].append({**r, "repeat": 0})
    return [groups[k] for k in sorted(groups)]


def averaged(rows: list[dict]) -> dict:
    """Headline metrics per repeat -> mean and spread (max - min)."""
    sums = [metrics.summarize(g) for g in by_repeat(rows)]
    out = {}
    for key, _ in HEADLINE:
        vals = [s["accuracy"][key] for s in sums if s["accuracy"][key] is not None]
        out[key] = (sum(vals) / len(vals), max(vals) - min(vals)) if vals else (None, None)
    for path in (("calibration", "ece"), ("health", "error_rate"), ("cost", "tokens_per_action")):
        vals = [s[path[0]][path[1]] for s in sums if s[path[0]][path[1]] is not None]
        out[path[1]] = (sum(vals) / len(vals), max(vals) - min(vals)) if vals else (None, None)
    out["repeats"] = len(sums)
    return out


def per_action(rows: list[dict], key: str) -> dict[str, float]:
    vals: dict[str, list[float]] = defaultdict(list)
    for r in rows:
        if r["scores"][key] is not None:
            vals[r["action_id"]].append(float(bool(r["scores"][key])))
    return {a: sum(v) / len(v) for a, v in vals.items()}


def sign_test(improved: int, worsened: int) -> float | None:
    n = improved + worsened
    if n == 0:
        return None
    return sum(math.comb(n, k) for k in range(improved, n + 1)) / 2 ** n


def paired(a_rows: list[dict], b_rows: list[dict], key: str) -> dict:
    a, b = per_action(a_rows, key), per_action(b_rows, key)
    shared = sorted(set(a) & set(b), key=int)
    deltas = {x: b[x] - a[x] for x in shared}
    improved = [x for x, d in deltas.items() if d > 0]
    worsened = [x for x, d in deltas.items() if d < 0]
    return {"n": len(shared), "net": sum(deltas.values()), "improved": improved, "worsened": worsened,
            "p_better": sign_test(len(improved), len(worsened)),
            "p_worse": sign_test(len(worsened), len(improved))}


def compare(run_a: Path, run_b: Path) -> str:
    a_all, b_all = load_rows(run_a / "results.jsonl"), load_rows(run_b / "results.jsonl")
    shared = {r["action_id"] for r in a_all} & {r["action_id"] for r in b_all}
    a_all = [r for r in a_all if r["action_id"] in shared]
    b_all = [r for r in b_all if r["action_id"] in shared]
    sa, sb = averaged(a_all), averaged(b_all)

    L = [f"# `{run_b.name}` vs `{run_a.name}`", "",
         f"{len(shared)} shared actions; repeats averaged: baseline {sa['repeats']}, candidate {sb['repeats']}.", "",
         "| metric | baseline (spread) | candidate (spread) | change |", "|---|---|---|---|"]
    for key, label in HEADLINE:
        (va, ra), (vb, rb) = sa[key], sb[key]
        delta = None if va is None or vb is None else vb - va
        L.append(f"| {label} | {pct(va)} ({pct(ra)}) | {pct(vb)} ({pct(rb)}) | "
                 f"{'–' if delta is None else f'{100 * delta:+.1f} pts'} |")
    L.append(f"| ECE | {num(sa['ece'][0], 3)} | {num(sb['ece'][0], 3)} | |")
    L.append(f"| Errors | {pct(sa['error_rate'][0])} | {pct(sb['error_rate'][0])} | |")
    ta, tb = sa["tokens_per_action"][0], sb["tokens_per_action"][0]
    L.append(f"| Tokens / action | {num(ta)} | {num(tb)} | {'–' if ta is None or tb is None else f'{tb - ta:+,.0f}'} |")
    L.append("")
    for key, label in (("severity_correct", "Severity (clear actions)"), ("action_correct", "Action type")):
        p = paired(a_all, b_all, key)
        L += [f"**{label}:** net {p['net']:+.1f} actions over {p['n']}; {len(p['improved'])} improved, "
              f"{len(p['worsened'])} worsened; sign test p(better) = {num(p['p_better'], 3)}, "
              f"p(worse) = {num(p['p_worse'], 3)}",
              f"- improved: {', '.join(p['improved']) or 'none'}",
              f"- worsened: {', '.join(p['worsened']) or 'none'}", ""]
    text = "\n".join(L)
    (run_b / f"compare_vs_{run_a.name}.md").write_text(text, encoding="utf-8")
    return text


def main() -> None:
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    print(compare(Path(sys.argv[1]), Path(sys.argv[2])))


if __name__ == "__main__":
    main()
