"""Background pipeline: perception -> rules -> reasoning -> graph check. Updates case status as it goes."""
from __future__ import annotations

import logging
import time

from .. import db
from ..config import settings
from ..rules_loader import load_rulebook
from ..tracing import dump, traceable
from . import graph as graph_mod
from . import perception as perception_mod
from . import reasoning as reasoning_mod

log = logging.getLogger("refai.pipeline")


def get_client():
    """None means mock mode (canned outputs, no API call)."""
    if settings.mock_gemini:
        return None
    from ..gemini_client import GeminiClient

    return GeminiClient()


def _pause() -> None:
    if settings.mock_gemini:
        time.sleep(0.7)  # lets the UI stepper show each stage in mock mode


def run_pipeline(case_id: str) -> None:
    case = db.get_case(case_id)
    if case is None:
        return
    usage: list[dict] = []
    try:
        _run(case_id, case, usage)
    except Exception as exc:  # surface the error to the UI instead of hanging
        log.exception("pipeline failed for case %s", case_id)
        db.update_case(case_id, status="error", error=f"{type(exc).__name__}: {exc}"[:500], usage=usage)


def _case_trace_inputs(inputs: dict) -> dict:
    case = inputs["case"]
    return {"case_id": inputs["case_id"], "mode": case.get("mode"), "description": case.get("description"),
            "views": len(case.get("video_paths") or []), "mock": settings.mock_gemini}


def _case_trace_outputs(out: dict | None) -> dict:
    if out is None:  # failed case; the exception is on the run
        return {}
    return {"decision": out["decision"], "graph_warnings": out["graph"]["warnings"]}


@traceable(name="refai.case", process_inputs=_case_trace_inputs, process_outputs=_case_trace_outputs)
def _run(case_id: str, case: dict, usage: list[dict]) -> dict:
    """One LangSmith trace per case (no-op when tracing is off). Raises so the trace records failures."""
    db.update_case(case_id, status="running", stage="perception", error=None)
    client = get_client()
    # Limits are enforced when accepting uploads. Never silently drop a saved view,
    # including when retrying an older case after MAX_VIEWS has been lowered.
    views = case["video_paths"]

    perception, u = perception_mod.run(client, views, case["description"])
    usage.append(u)
    _pause()
    db.update_case(case_id, stage="rules", perception=perception.model_dump(mode="json"), usage=usage)

    book = load_rulebook(settings.rules_dir)  # re-read so new Markdown Laws apply without a restart
    _pause()
    db.update_case(case_id, stage="reasoning")

    reasoning, u = reasoning_mod.run(client, perception, case["description"], book)
    usage.append(u)
    _pause()
    db.update_case(case_id, stage="graph", usage=usage)

    decision, graph = _graph_check(reasoning, book)
    db.update_case(case_id, decision=decision, graph=graph, rules_grounded=int(book.grounded),
                   status="done", stage="done", usage=usage)
    return {"decision": decision, "graph": graph}


@traceable(name="graph_check", process_inputs=lambda i: {"proposed": dump(i["reasoning"]),
                                                         "grounded": i["book"].grounded,
                                                         "valid_ids": sorted(i["book"].valid_ids())},
           process_outputs=lambda o: {} if o is None else {"cited_rules": o[0]["cited_rules"],
                                                            "warnings": o[1]["warnings"]})
def _graph_check(reasoning, book) -> tuple[dict, dict]:
    """Citation guard + graph repair; its warnings show where the model cited Laws that aren't loaded."""
    valid_ids = book.valid_ids()
    cited, warnings = graph_mod.clean_citations(reasoning.decision, valid_ids, book.grounded)
    graph = graph_mod.validate_graph(reasoning.graph, reasoning.decision, valid_ids, book.grounded, cited)
    graph["warnings"] = warnings + graph["warnings"]
    decision = reasoning.decision.model_dump(mode="json")
    decision["cited_rules"] = cited
    return decision, graph
