"""Canned responses for MOCK_GEMINI=1 (local UI development without an API key).

The UI shows a "Mock mode" banner whenever these are in use; they are never a real analysis.
"""
from __future__ import annotations

from ..rules_loader import RuleBook
from ..schemas import (ActionType, Decision, FeedbackOut, FootageQuality, GraphEdge, GraphNode, Location,
                       NodeType, Observation, PerceptionOut, ReasoningGraph, ReasoningOut, Relation, Restart,
                       Severity)


def usage(call: str) -> dict:
    return {"call": call, "model": "mock", "prompt_tokens": 0, "output_tokens": 0, "thinking_tokens": 0,
            "total_tokens": 0, "latency_s": 0.0}


def perception(n_views: int) -> PerceptionOut:
    last_view = max(0, n_views - 1)
    return PerceptionOut(
        incident_detected=True,
        incident_timestamp_s=4.0,
        summary="[MOCK] A defender slides in from the side as the attacker dribbles near the edge of the box.",
        observations=[
            Observation(id="o1", timestamp_s=3.2, view=0, description="[MOCK] Attacker in blue knocks the ball past the defender."),
            Observation(id="o2", timestamp_s=3.9, view=0, description="[MOCK] Defender in red goes to ground with a sliding challenge, leading leg extended."),
            Observation(id="o3", timestamp_s=4.1, view=last_view, description="[MOCK] Defender's foot meets the attacker's standing ankle; the ball is already gone."),
            Observation(id="o4", timestamp_s=4.4, view=0, description="[MOCK] Attacker falls; contact appears to be inside the penalty area line."),
        ],
        location=Location.INSIDE_PENALTY_AREA,
        footage_quality=FootageQuality.FAIR,
        limitations="[MOCK] Single broadcast angle; the penalty-area line is partly hidden.",
    )


def reasoning(p: PerceptionOut, book: RuleBook) -> ReasoningOut:
    ids = book.valid_ids()
    r_foul = "L12.1" if "L12.1" in ids else ("L12" if book.grounded is False or "L12" in ids else sorted(ids)[0])
    r_pk = "L14" if (not book.grounded or "L14" in ids) else r_foul
    decision = Decision(
        severity=Severity.OFFENCE_NO_CARD, action_type=ActionType.TACKLE, restart=Restart.PENALTY_KICK,
        confidence=0.66, review_recommended=True,
        explanation="[MOCK] The sliding tackle misses the ball and trips the attacker, which is careless "
                    "under Law 12. Contact appears inside the penalty area, so the restart is a penalty kick.",
        key_factors=["[MOCK] Ball already played away before contact", "[MOCK] Contact on standing ankle",
                     "[MOCK] Incident inside the penalty area"],
        cited_rules=[r_foul, r_pk],
    )
    n = lambda **kw: GraphNode(timestamp_s=None, view=None, rule_id=None, confidence=0.7, **kw)  # noqa: E731
    graph = ReasoningGraph(
        nodes=[
            GraphNode(id="e1", type=NodeType.EVIDENCE, label="Ball played away first", detail=p.observations[0].description,
                      timestamp_s=3.2, view=0, rule_id=None, confidence=0.8),
            GraphNode(id="e2", type=NodeType.EVIDENCE, label="Contact on standing ankle", detail=p.observations[2].description,
                      timestamp_s=4.1, view=p.observations[2].view, rule_id=None, confidence=0.7),
            GraphNode(id="e3", type=NodeType.EVIDENCE, label="Contact inside penalty area", detail=p.observations[3].description,
                      timestamp_s=4.4, view=0, rule_id=None, confidence=0.55),
            GraphNode(id="e4", type=NodeType.EVIDENCE, label="Moderate speed, no studs up", detail="[MOCK] Challenge speed is moderate; studs are not raised.",
                      timestamp_s=3.9, view=0, rule_id=None, confidence=0.6),
            GraphNode(id="r1", type=NodeType.RULE, label="Tripping is a direct free kick offence", detail="[MOCK] Law 12: tripping careless/reckless/excessive force.",
                      timestamp_s=None, view=None, rule_id=r_foul, confidence=0.9),
            GraphNode(id="r2", type=NodeType.RULE, label="Penalty kick for offence in area", detail="[MOCK] Law 14 penalty kick.",
                      timestamp_s=None, view=None, rule_id=r_pk, confidence=0.9),
            n(id="i1", type=NodeType.INFERENCE, label="Careless trip, not reckless", detail="[MOCK] Lack of care but no disregard of danger."),
            n(id="i2", type=NodeType.INFERENCE, label="Restart is a penalty kick", detail="[MOCK] Offence location inside the area."),
            n(id="decision", type=NodeType.DECISION, label="Offence + No Card", detail=decision.explanation),
        ],
        edges=[
            GraphEdge(source="e1", target="i1", relation=Relation.SUPPORTS),
            GraphEdge(source="e2", target="i1", relation=Relation.SUPPORTS),
            GraphEdge(source="e4", target="i1", relation=Relation.CONTRADICTS),
            GraphEdge(source="r1", target="i1", relation=Relation.APPLIES_TO),
            GraphEdge(source="e3", target="i2", relation=Relation.SUPPORTS),
            GraphEdge(source="r2", target="i2", relation=Relation.APPLIES_TO),
            GraphEdge(source="i1", target="decision", relation=Relation.LEADS_TO),
            GraphEdge(source="i2", target="decision", relation=Relation.LEADS_TO),
        ],
    )
    return ReasoningOut(decision=decision, graph=graph)


def feedback(verdict: dict, graph: dict) -> FeedbackOut:
    ref = verdict["vs_expert"] or verdict["vs_ai"]
    ids = [n["id"] for n in graph["nodes"] if n["type"] != "decision"]
    return FeedbackOut(
        assessment=f"[MOCK] Your call scored {ref['points']}/100 against the reference "
                   f"({ref['reference']['severity']}, {ref['reference']['action_type']}).",
        strengths=["[MOCK] You described the challenge type."],
        gaps=["[MOCK] You did not mention where the contact happened relative to the penalty area."],
        misconceptions=[] if ref["points"] >= 60 else ["[MOCK] Missing the ball does not by itself make a challenge reckless."],
        rule_refs=[n["rule_id"] for n in graph["nodes"] if n.get("rule_id")][:2],
        personalized_tip="[MOCK] Check the point of contact before deciding the restart.",
        score=min(100, ref["points"] + 10),
        addressed_node_ids=ids[:2],
        missed_node_ids=ids[2:4],
    )
