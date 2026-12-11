"""Scoring. Pure functions over result rows (one dict per action and repeat, as written by evals.run).

No confidence intervals: on ~40 dev actions a change is judged by counting fixed vs broken actions
against the noise floor (see EVAL_PLAN.md §7).
"""
from __future__ import annotations

import math
from collections import Counter, defaultdict

from app.pipeline.training import _compare
from app.schemas import Severity

# USD per 1M tokens. Fill in from the Gemini pricing page for the model you run; unknown models -> no cost.
PRICES: dict[str, dict[str, float]] = {
    # "gemini-3.8-flash": {"input": 0.0, "output": 0.0},   # output price also applies to thinking tokens
}

SEVERITIES = [Severity.NO_OFFENCE.value, Severity.OFFENCE_NO_CARD.value,
              Severity.OFFENCE_YELLOW.value, Severity.OFFENCE_RED.value]
GRADE = {s: i for i, s in enumerate(SEVERITIES)}  # ordinal, for "within one grade"
INCONCLUSIVE = Severity.INCONCLUSIVE.value
REVIEW_THRESHOLD = 0.7  # the reasoning prompt's review_recommended rule


# ---------- per-row scoring (used by evals.run) ----------

def score_row(gold: dict, decision: dict | None) -> dict:
    """gold: {severity, action, offence, borderline}. decision: app Decision dict or None (pipeline error)."""
    if decision is None:
        return {"severity_correct": False if gold["severity"] else None,
                "action_correct": False if gold["action"] else None,
                "offence_correct": False if gold["offence"] is not None else None,
                "within_one": False if gold["severity"] else None,
                "abstained": None, "flagged": None, "points": None}
    sev, act = decision["severity"], decision["action_type"]
    abstained = sev == INCONCLUSIVE
    pred_offence = None if abstained else sev != Severity.NO_OFFENCE.value
    out = {
        "severity_correct": (sev == gold["severity"]) if gold["severity"] else None,
        "action_correct": (act == gold["action"]) if gold["action"] else None,
        "offence_correct": (pred_offence == gold["offence"]) if gold["offence"] is not None else None,
        "within_one": (not abstained and abs(GRADE[sev] - GRADE[gold["severity"]]) <= 1) if gold["severity"] else None,
        "abstained": abstained,
        "flagged": abstained or bool(decision.get("review_recommended")),
        "points": None,
    }
    if gold["severity"] and gold["action"]:
        out["points"] = _compare({"severity": sev, "action_type": act},
                                 {"severity": gold["severity"], "action_type": gold["action"]})["points"]
    return out


# ---------- helpers ----------

def _mean(xs) -> float | None:
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


def _p95(xs) -> float | None:
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    return xs[min(len(xs) - 1, math.ceil(0.95 * len(xs)) - 1)]


def balanced_accuracy(pairs: list[tuple[str, str | None]]) -> float | None:
    """Mean per-class recall over the gold classes present. pairs: (gold, pred); pred None = wrong."""
    by_class: dict[str, list[bool]] = defaultdict(list)
    for gold, pred in pairs:
        by_class[gold].append(pred == gold)
    if not by_class:
        return None
    return sum(sum(v) / len(v) for v in by_class.values()) / len(by_class)


def confusion(pairs: list[tuple[str, str | None]]) -> dict[str, Counter]:
    m: dict[str, Counter] = defaultdict(Counter)
    for gold, pred in pairs:
        m[gold][pred if pred is not None else "(error)"] += 1
    return m


def prf(pairs: list[tuple[bool, bool | None]]) -> dict:
    """Offence = positive class. pred None (abstained/error) counts as a negative prediction."""
    tp = sum(1 for g, p in pairs if g and p)
    fp = sum(1 for g, p in pairs if not g and p)
    fn = sum(1 for g, p in pairs if g and not p)
    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / (tp + fn) if tp + fn else None
    f1 = 2 * precision * recall / (precision + recall) if precision and recall else None
    return {"precision": precision, "recall": recall, "f1": f1}


def ece(conf_correct: list[tuple[float, bool]], bins: int = 10) -> tuple[float | None, list[dict]]:
    if not conf_correct:
        return None, []
    table, total, n = [], 0.0, len(conf_correct)
    for b in range(bins):
        lo, hi = b / bins, (b + 1) / bins
        inside = [(c, ok) for c, ok in conf_correct if lo <= c < hi or (b == bins - 1 and c == 1.0)]
        if not inside:
            continue
        conf = sum(c for c, _ in inside) / len(inside)
        acc = sum(ok for _, ok in inside) / len(inside)
        total += len(inside) / n * abs(acc - conf)
        table.append({"bin": f"{lo:.1f}-{hi:.1f}", "n": len(inside), "confidence": conf, "accuracy": acc})
    return total, table


def risk_coverage(conf_correct: list[tuple[float, bool]]) -> dict:
    """Answer the most confident first. AURC = mean error rate over all coverage levels."""
    if not conf_correct:
        return {"aurc": None, "acc_at_80": None, "curve": []}
    ranked = sorted(conf_correct, key=lambda x: -x[0])
    curve, errors = [], 0
    for k, (_, ok) in enumerate(ranked, start=1):
        errors += not ok
        curve.append({"coverage": k / len(ranked), "risk": errors / k, "threshold": ranked[k - 1][0]})
    k80 = max(1, math.ceil(0.8 * len(ranked)))
    return {"aurc": sum(p["risk"] for p in curve) / len(curve),
            "acc_at_80": 1 - curve[k80 - 1]["risk"], "curve": curve}


def call_usage(row: dict, call: str) -> dict | None:
    return next((u for u in row.get("usage") or [] if u.get("call") == call), None)


def row_cost(row: dict) -> float | None:
    total = 0.0
    for u in row.get("usage") or []:
        price = PRICES.get(u.get("model") or "")
        if price is None:
            return None
        out_tokens = (u.get("output_tokens") or 0) + (u.get("thinking_tokens") or 0)
        total += ((u.get("prompt_tokens") or 0) * price["input"] + out_tokens * price["output"]) / 1e6
    return total


# ---------- run-level summary ----------

def first_repeat(rows: list[dict]) -> list[dict]:
    """One row per action: the lowest repeat index."""
    best: dict[str, dict] = {}
    for r in rows:
        cur = best.get(r["action_id"])
        if cur is None or r.get("repeat", 0) < cur.get("repeat", 0):
            best[r["action_id"]] = r
    return sorted(best.values(), key=lambda r: int(r["action_id"]))


def noise_floor(rows: list[dict]) -> dict | None:
    """Clear actions whose (severity, action) answer differs between repeats. None if no repeats.
    Only repeats that produced an answer count: an error is not a change of mind."""
    by_action: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        if r.get("pred"):
            by_action[r["action_id"]].append(r)
    multi = {a: rs for a, rs in by_action.items() if len(rs) > 1}
    if not multi:
        return None
    flips = []
    for a, rs in multi.items():
        if not rs[0]["gold"]["severity"]:
            continue
        answers = {(r["pred"] or {}).get("severity") for r in rs}, {(r["pred"] or {}).get("action_type") for r in rs}
        if len(answers[0]) > 1 or len(answers[1]) > 1:
            flips.append(a)
    return {"actions_repeated": len(multi), "flipped": len(flips), "flipped_ids": sorted(flips, key=int)}


def summarize(all_rows: list[dict]) -> dict:
    rows = first_repeat(all_rows)
    clear = [r for r in rows if r["gold"]["severity"]]
    border = [r for r in rows if r["gold"]["borderline"]]
    ok = [r for r in rows if not r.get("error")]

    def pred(r, key):
        return (r["pred"] or {}).get(key)

    sev_pairs = [(r["gold"]["severity"], pred(r, "severity")) for r in clear]
    act_pairs = [(r["gold"]["action"], pred(r, "action_type")) for r in rows if r["gold"]["action"]]
    sev_ba, act_ba = balanced_accuracy(sev_pairs), balanced_accuracy(act_pairs)
    answered = [r for r in clear if r["pred"] and pred(r, "severity") != INCONCLUSIVE]
    conf_correct = [(float(pred(r, "confidence")), bool(r["scores"]["severity_correct"]))
                    for r in clear if r["pred"]]
    ece_value, reliability = ece(conf_correct)
    rc = risk_coverage(conf_correct)

    flagged_clear = [r for r in clear if r["pred"] and r["scores"]["flagged"]]
    wrong_clear = [r for r in clear if r["pred"] and not r["scores"]["severity_correct"]]
    flag_and_wrong = [r for r in flagged_clear if not r["scores"]["severity_correct"]]

    def rate(sub, key):
        sub = [r for r in sub if r["pred"]]
        return sum(bool(r["scores"][key]) for r in sub) / len(sub) if sub else None

    usage_rows = [r for r in rows if r.get("usage")]
    cost_by_call = {}
    for call in ("perception", "reasoning"):
        us = [call_usage(r, call) for r in usage_rows]
        us = [u for u in us if u]
        cost_by_call[call] = {k: {"mean": _mean(u.get(k) for u in us), "p95": _p95(u.get(k) for u in us)}
                              for k in ("prompt_tokens", "output_tokens", "thinking_tokens", "latency_s")}
        cost_by_call[call]["calls"] = len(us)
    costs = [row_cost(r) for r in usage_rows]
    costs_all = [row_cost(r) for r in all_rows if r.get("usage")]  # includes repeats

    red = [r for r in clear if r["gold"]["severity"] == Severity.OFFENCE_RED.value]
    return {
        "n_actions": len(rows), "n_rows": len(all_rows), "n_clear": len(clear), "n_borderline": len(border),
        "accuracy": {
            "leaderboard": (sev_ba + act_ba) / 2 if sev_ba is not None and act_ba is not None else None,
            "severity_balanced": sev_ba,
            "action_balanced": act_ba,
            "severity_acc": _mean(r["scores"]["severity_correct"] for r in clear),
            "action_acc": _mean(r["scores"]["action_correct"] for r in rows if r["gold"]["action"]),
            "within_one_grade": _mean(r["scores"]["within_one"] for r in clear),
            "offence": prf([(r["gold"]["offence"], (pred(r, "severity") not in (None, INCONCLUSIVE, Severity.NO_OFFENCE.value)))
                            for r in clear if r["gold"]["offence"] is not None]),
            "answered_severity_acc": _mean(r["scores"]["severity_correct"] for r in answered),
            "coverage": len(answered) / len(clear) if clear else None,
            "mean_points": _mean(r["scores"]["points"] for r in clear),
            "red_card_recall": _mean(r["scores"]["severity_correct"] for r in red) if red else None,
            "n_red": len(red),
        },
        "confusion": {"severity": confusion(sev_pairs), "action": confusion(act_pairs)},
        "calibration": {
            "ece": ece_value, "reliability": reliability, "aurc": rc["aurc"], "acc_at_80_coverage": rc["acc_at_80"],
            "flag_precision": len(flag_and_wrong) / len(flagged_clear) if flagged_clear else None,
            "flag_recall": len(flag_and_wrong) / len(wrong_clear) if wrong_clear else None,
            "inconclusive_rate_clear": rate(clear, "abstained"),
            "flag_rate_clear": rate(clear, "flagged"),
            "flag_rate_borderline": rate(border, "flagged"),
        },
        "health": {
            "error_rate": sum(1 for r in rows if r.get("error")) / len(rows) if rows else None,
            "schema_failure_rate": sum(1 for r in rows if "schema" in (r.get("error") or "")) / len(rows) if rows else None,
            "citation_drop_rate": _mean(r["citations_dropped"] > 0 for r in ok if "citations_dropped" in r),
            "graph_fallback_rate": _mean(bool((r.get("graph") or {}).get("fallback")) for r in ok),
            "perception_cache_hits": sum(1 for r in rows if r.get("perception_cached")),
        },
        "cost": {
            "by_call": cost_by_call,
            "tokens_per_action": _mean(sum(u.get("total_tokens") or 0 for u in r["usage"]) for r in usage_rows),
            "wall_s": {"mean": _mean(r.get("wall_s") for r in rows), "p95": _p95(r.get("wall_s") for r in rows)},
            "usd_per_action": _mean(costs) if costs and all(c is not None for c in costs) else None,
            "usd_total": sum(costs_all) if costs_all and all(c is not None for c in costs_all) else None,
        },
        "noise": noise_floor(all_rows),
    }
