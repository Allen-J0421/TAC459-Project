from app.pipeline.graph import clean_citations, validate_graph
from app.schemas import Decision, ReasoningGraph

VALID = {"L12", "L12.1", "L12.3"}


def decision(**kw):
    base = dict(severity="Offence + No Card", action_type="Tackle", restart="Direct Free Kick", confidence=0.8,
                review_recommended=False, explanation="x", key_factors=["late", "ankle contact"],
                cited_rules=["L12.1"])
    base.update(kw)
    return Decision(**base)


def node(id, type, rule_id=None, ts=None):
    return dict(id=id, type=type, label=id, detail=id, timestamp_s=ts, view=0 if ts is not None else None,
                rule_id=rule_id, confidence=0.7)


def graph(nodes, edges):
    return ReasoningGraph(nodes=nodes, edges=[dict(source=s, target=t, relation=r) for s, t, r in edges])


def test_citation_guard_drops_hallucinated_rule_and_downgrades_unknown_section():
    g = graph([node("e1", "evidence", ts=1.0), node("e2", "evidence", ts=2.0),
               node("r1", "rule", "L99.9"), node("r2", "rule", "L12.7"), node("d", "decision")],
              [("e1", "d", "supports"), ("r1", "d", "applies_to"), ("r2", "d", "applies_to"), ("e2", "d", "supports")])
    out = validate_graph(g, decision(), VALID, grounded=True)
    ids = {n["id"] for n in out["nodes"]}
    assert "r1" not in ids
    r2 = next(n for n in out["nodes"] if n["id"] == "r2")
    assert r2["rule_id"] == "L12"
    assert any("L99.9" in w for w in out["warnings"])
    assert all(e["source"] != "r1" for e in out["edges"])


def test_cycle_broken_decision_is_single_sink_and_last_layer():
    g = graph([node("e1", "evidence", ts=1.0), node("e2", "evidence", ts=2.0), node("i1", "inference"),
               node("i2", "inference"), node("r1", "rule", "L12.1"), node("decision", "decision")],
              [("e1", "i1", "supports"), ("i1", "i2", "leads_to"), ("i2", "i1", "leads_to"),
               ("r1", "i1", "applies_to"), ("decision", "e1", "supports"), ("i2", "decision", "leads_to"),
               ("e1", "ghost", "supports")])
    out = validate_graph(g, decision(), VALID, grounded=True)
    import networkx as nx
    G = nx.DiGraph([(e["source"], e["target"]) for e in out["edges"]])
    G.add_nodes_from(n["id"] for n in out["nodes"])
    assert nx.is_directed_acyclic_graph(G)
    sinks = [n for n in G if G.out_degree(n) == 0]
    assert sinks == ["decision"]  # e2 (dangling) got connected
    layers = {n["id"]: n["layer"] for n in out["nodes"]}
    assert layers["decision"] == max(layers.values())
    assert not out["fallback"]


def test_fallback_when_no_evidence():
    g = graph([node("x", "inference")], [])
    out = validate_graph(g, decision(), VALID, grounded=True)
    assert out["fallback"]
    types = [n["type"] for n in out["nodes"]]
    assert types.count("evidence") == 2 and types.count("decision") == 1 and "rule" in types


def test_ungrounded_accepts_law_level_but_marks_unverified():
    g = graph([node("e1", "evidence", ts=1.0), node("e2", "evidence", ts=2.0), node("r1", "rule", "L12"),
               node("r2", "rule", "L42"), node("decision", "decision")], [])
    out = validate_graph(g, decision(cited_rules=["L12", "L42"]), set(), grounded=False)
    rules = [n for n in out["nodes"] if n["type"] == "rule"]
    assert [r["rule_id"] for r in rules] == ["L12"] and rules[0]["unverified"]
    cited, warns = clean_citations(decision(cited_rules=["L12", "L42"]), set(), grounded=False)
    assert cited == ["L12"] and warns
