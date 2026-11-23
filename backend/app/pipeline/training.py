"""Training mode: deterministic verdict scoring, trainee history, and Gemini call 3 (feedback)."""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from .. import db
from ..schemas import FeedbackOut, Severity
from ..tracing import dump, step_outputs, traceable
from . import mock

PROMPT = (Path(__file__).resolve().parents[1] / "prompts" / "feedback.md").read_text(encoding="utf-8")
NO_OFFENCE = Severity.NO_OFFENCE.value
INCONCLUSIVE = Severity.INCONCLUSIVE.value


def _compare(answer: dict, ref: dict) -> dict:
    action_match = answer["action_type"] == ref["action_type"]
    if ref["severity"] == INCONCLUSIVE:
        return {"reference": ref, "severity_match": None, "offence_agrees": None,
                "action_match": action_match, "points": 100 if action_match else 0}
    exact = answer["severity"] == ref["severity"]
    offence_agrees = (answer["severity"] != NO_OFFENCE) == (ref["severity"] != NO_OFFENCE)
    severity_points = 60 if exact else (30 if offence_agrees else 0)
    return {"reference": ref, "severity_match": exact, "offence_agrees": offence_agrees,
            "action_match": action_match, "points": severity_points + (40 if action_match else 0)}


def score_verdict(answer: dict, ai_decision: dict, expert_label: dict | None = None) -> dict:
    """Severity exact = 60 pts (30 if only offence/no-offence agrees), action type = 40 pts."""
    ai_ref = {"severity": ai_decision["severity"], "action_type": ai_decision["action_type"]}
    return {
        "vs_ai": _compare(answer, ai_ref),
        "vs_expert": _compare(answer, expert_label) if expert_label else None,
    }


def _reference(verdict: dict) -> dict:
    return verdict["vs_expert"] or verdict["vs_ai"]


def profile_stats(profile_id: str) -> dict:
    attempts = db.list_attempts(profile_id, limit=200)
    n = len(attempts)
    if n == 0:
        return {"attempts": 0, "avg_points": None, "avg_rationale_score": None, "severity_accuracy": None,
                "action_accuracy": None, "by_action_type": [], "common_confusions": [], "recent": []}
    refs = [_reference(a["verdict"]) for a in attempts]
    sev_known = [r for r in refs if r["severity_match"] is not None]
    by_action: dict[str, list[int]] = {}
    confusions: Counter = Counter()
    for a, r in zip(attempts, refs):
        ref_action = r["reference"]["action_type"]
        by_action.setdefault(ref_action, [0, 0])
        by_action[ref_action][0] += 1
        by_action[ref_action][1] += int(r["action_match"])
        if r["severity_match"] is False:
            confusions[(a["answer"]["severity"], r["reference"]["severity"])] += 1
    return {
        "attempts": n,
        "avg_points": round(sum(r["points"] for r in refs) / n, 1),
        "avg_rationale_score": round(sum(a["feedback"]["score"] for a in attempts) / n, 1),
        "severity_accuracy": round(sum(r["severity_match"] for r in sev_known) / len(sev_known), 2) if sev_known else None,
        "action_accuracy": round(sum(r["action_match"] for r in refs) / n, 2),
        "by_action_type": [{"action_type": k, "attempts": v[0], "correct": v[1]} for k, v in sorted(by_action.items())],
        "common_confusions": [{"you_said": y, "reference": ref, "count": c} for (y, ref), c in confusions.most_common(3)],
        "recent": [{"case_id": a["case_id"], "created_at": a["created_at"], "points": r["points"],
                    "rationale_score": a["feedback"]["score"]} for a, r in zip(attempts[:10], refs[:10])],
    }


def history_summary(profile_id: str) -> str:
    stats = profile_stats(profile_id)
    if not stats["attempts"]:
        return "No previous attempts (first training clip)."
    lines = [
        f"Previous attempts: {stats['attempts']}. Average verdict points: {stats['avg_points']}/100. "
        f"Average rationale score: {stats['avg_rationale_score']}/100.",
    ]
    if stats["severity_accuracy"] is not None:
        lines.append(f"Severity accuracy: {int(stats['severity_accuracy'] * 100)}%. "
                     f"Action-type accuracy: {int(stats['action_accuracy'] * 100)}%.")
    for c in stats["common_confusions"]:
        lines.append(f"Repeated confusion: answered '{c['you_said']}' when the reference was '{c['reference']}' ({c['count']}x).")
    weak = [b for b in stats["by_action_type"] if b["attempts"] >= 1 and b["correct"] / b["attempts"] < 0.5]
    if weak:
        lines.append("Weak action types: " + ", ".join(b["action_type"] for b in weak) + ".")
    recent_gaps = [g for a in db.list_attempts(profile_id, limit=3) for g in a["feedback"].get("gaps", [])]
    if recent_gaps:
        lines.append("Recent gaps: " + "; ".join(recent_gaps[:4]))
    return "\n".join(lines)


def _feedback_trace_inputs(inputs: dict) -> dict:
    case = inputs.get("case") or {}
    return {"case_id": case.get("id"), **{k: dump(v) for k, v in inputs.items() if k not in ("client", "case")}}


@traceable(name="refai.feedback", process_inputs=_feedback_trace_inputs, process_outputs=step_outputs)
def run_feedback(client, case: dict, answer: dict, rationale: str, verdict: dict, history: str) -> tuple[FeedbackOut, dict]:
    if client is None:
        fb, usage = mock.feedback(verdict, case["graph"]), mock.usage("feedback")
    else:
        payload = {
            "refai_decision": case["decision"],
            "refai_graph_nodes": [{k: n[k] for k in ("id", "type", "label", "detail", "rule_id")}
                                  for n in case["graph"]["nodes"]],
            "expert_label": case.get("expert_label"),
            "trainee_answer": answer,
            "trainee_rationale": rationale,
            "verdict_comparison": verdict,
            "trainee_history": history,
        }
        fb, usage = client.generate(call="feedback", contents=[json.dumps(payload, indent=1)],
                                    out=FeedbackOut, system=PROMPT)
    valid = {n["id"] for n in case["graph"]["nodes"] if n["type"] != "decision"}
    fb.addressed_node_ids = [i for i in fb.addressed_node_ids if i in valid]
    fb.missed_node_ids = [i for i in fb.missed_node_ids if i in valid and i not in fb.addressed_node_ids]
    fb.score = max(0, min(100, fb.score))
    return fb, usage
