"""Reasoning-graph validation, repair and layout (networkx, as in the Class 7 knowledge-graph demo).

The LLM proposes nodes/edges; this module guarantees what the UI relies on:
- every edge connects known nodes, no self-loops/duplicates, and the graph is a DAG;
- exactly one `decision` node, and it is the only sink (every node reaches it);
- citation guard: rule nodes must cite an ID that exists in the loaded Laws;
- a column (`layer`) and row (`order`) for each node, from topological generations.
If the result is too thin to be useful, a simple graph is rebuilt from the decision's key factors.
"""
from __future__ import annotations

import re

import networkx as nx

from ..schemas import Decision, NodeType, ReasoningGraph, Relation

LAW_LEVEL = re.compile(r"^L(1[0-7]|[1-9])$")
TYPE_RANK = {"evidence": 0, "rule": 0, "inference": 1, "decision": 2}
TYPE_ORDER = {"evidence": 0, "rule": 1, "inference": 2, "decision": 3}
DEFAULT_RELATION = {"evidence": Relation.SUPPORTS.value, "rule": Relation.APPLIES_TO.value,
                    "inference": Relation.LEADS_TO.value}


def check_rule_id(rule_id: str | None, valid_ids: set[str], grounded: bool) -> tuple[str | None, str | None]:
    """Return (accepted_id, warning). accepted_id is None when the citation must be dropped."""
    rid = (rule_id or "").strip().strip("[]")
    if not rid:
        return None, "rule node without a rule id"
    law = rid.split(".")[0]
    if grounded:
        if rid in valid_ids:
            return rid, None
        if law in valid_ids:
            return law, f"{rid} not found in loaded text; shown at Law level ({law})"
        return None, f"{rid} is not in the loaded Laws"
    if LAW_LEVEL.match(law):
        return rid, None  # ungrounded: accepted but marked unverified
    return None, f"{rid} is not a valid Law reference"


def clean_citations(decision: Decision, valid_ids: set[str], grounded: bool) -> tuple[list[str], list[str]]:
    cited, warnings = [], []
    for rid in decision.cited_rules:
        accepted, warn = check_rule_id(rid, valid_ids, grounded)
        if warn:
            warnings.append(f"Citation {warn}")
        if accepted and accepted not in cited:
            cited.append(accepted)
    return cited, warnings


def _decision_node(decision: Decision) -> dict:
    return {
        "id": "decision", "type": "decision",
        "label": f"{decision.severity.value} · {decision.action_type.value}",
        "detail": decision.explanation, "timestamp_s": None, "view": None, "rule_id": None,
        "confidence": decision.confidence, "unverified": False,
    }


def fallback_graph(decision: Decision, cited: list[str], grounded: bool, warnings: list[str]) -> dict:
    nodes = [_decision_node(decision)]
    edges = []
    for i, factor in enumerate(decision.key_factors[:5], start=1):
        nodes.append({"id": f"e{i}", "type": "evidence", "label": factor[:60], "detail": factor,
                      "timestamp_s": None, "view": None, "rule_id": None, "confidence": decision.confidence,
                      "unverified": False})
        edges.append({"source": f"e{i}", "target": "decision", "relation": Relation.SUPPORTS.value})
    for i, rid in enumerate(cited[:4], start=1):
        nodes.append({"id": f"r{i}", "type": "rule", "label": rid, "detail": f"Cited rule {rid}",
                      "timestamp_s": None, "view": None, "rule_id": rid, "confidence": decision.confidence,
                      "unverified": not grounded})
        edges.append({"source": f"r{i}", "target": "decision", "relation": Relation.APPLIES_TO.value})
    return _layout(nodes, edges, warnings + ["Model graph was unusable; built a simple graph from key factors."],
                   fallback=True)


def _layout(nodes: list[dict], edges: list[dict], warnings: list[str], fallback: bool) -> dict:
    G = nx.DiGraph()
    G.add_nodes_from(n["id"] for n in nodes)
    G.add_edges_from((e["source"], e["target"]) for e in edges)
    layer = {}
    for depth, generation in enumerate(nx.topological_generations(G)):
        for nid in generation:
            layer[nid] = depth
    by_id = {n["id"]: n for n in nodes}
    others = [layer[n] for n in layer if by_id[n]["type"] != "decision"]
    layer["decision"] = max(others, default=-1) + 1
    columns: dict[int, list[dict]] = {}
    for n in nodes:
        n["layer"] = layer[n["id"]]
        columns.setdefault(n["layer"], []).append(n)
    for col in columns.values():
        col.sort(key=lambda n: (TYPE_ORDER[n["type"]], n["timestamp_s"] if n["timestamp_s"] is not None else 1e9, n["id"]))
        for i, n in enumerate(col):
            n["order"] = i
    nodes.sort(key=lambda n: (n["layer"], n["order"]))
    return {"nodes": nodes, "edges": edges, "warnings": warnings, "fallback": fallback}


def validate_graph(raw: ReasoningGraph, decision: Decision, valid_ids: set[str], grounded: bool,
                   cited: list[str] | None = None) -> dict:
    warnings: list[str] = []
    cited = cited if cited is not None else clean_citations(decision, valid_ids, grounded)[0]
    nodes: dict[str, dict] = {}

    for n in raw.nodes:
        nid = (n.id or "").strip()
        if not nid or nid in nodes:
            continue
        d = n.model_dump(mode="json")
        d["id"], d["unverified"] = nid, False
        if n.type == NodeType.RULE:
            accepted, warn = check_rule_id(n.rule_id, valid_ids, grounded)
            if accepted is None:
                warnings.append(f"Dropped rule node '{n.label}': {warn}")
                continue
            if warn:
                warnings.append(warn)
            d["rule_id"], d["unverified"] = accepted, not grounded
        else:
            d["rule_id"] = None
        if n.type != NodeType.EVIDENCE:
            d["timestamp_s"], d["view"] = None, None
        nodes[nid] = d

    # exactly one decision node, id "decision"
    alias: dict[str, str] = {}
    decision_ids = [i for i, d in nodes.items() if d["type"] == "decision"]
    for i in decision_ids:
        alias[i] = "decision"
        del nodes[i]
    nodes["decision"] = _decision_node(decision)

    G = nx.DiGraph()
    G.add_nodes_from(nodes)
    for e in raw.edges:
        s, t = alias.get(e.source, e.source), alias.get(e.target, e.target)
        if s not in nodes or t not in nodes or s == t or G.has_edge(s, t):
            continue
        if s == "decision":
            warnings.append(f"Dropped edge leaving the decision node (decision -> {t})")
            continue
        G.add_edge(s, t, relation=e.relation.value)

    # break cycles: prefer removing edges that go "backwards" in the evidence -> decision order
    while True:
        try:
            cycle = nx.find_cycle(G)
        except nx.NetworkXNoCycle:
            break
        backward = [(u, v) for u, v, *_ in cycle if TYPE_RANK[nodes[u]["type"]] >= TYPE_RANK[nodes[v]["type"]]]
        u, v = (backward or [(cycle[-1][0], cycle[-1][1])])[0]
        G.remove_edge(u, v)
        warnings.append(f"Removed edge {u} -> {v} to break a cycle")

    # every node must reach the decision: connect dangling sinks to it
    for nid in list(G.nodes):
        if nid != "decision" and G.out_degree(nid) == 0:
            G.add_edge(nid, "decision", relation=DEFAULT_RELATION[nodes[nid]["type"]])

    n_evidence = sum(1 for d in nodes.values() if d["type"] == "evidence")
    if n_evidence == 0 or len(nodes) < 3:
        return fallback_graph(decision, cited, grounded, warnings)

    edges = [{"source": u, "target": v, "relation": data["relation"]} for u, v, data in G.edges(data=True)]
    return _layout(list(nodes.values()), edges, warnings, fallback=False)
