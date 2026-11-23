"""Optional LangSmith tracing (off unless LANGSMITH_TRACING=true and LANGSMITH_API_KEY are set).

When on, each case is one trace:
    refai.case -> perception -> gemini.upload_video (per view), gemini:perception (llm)
               -> reasoning  -> gemini:reasoning (llm)
               -> graph_check (citation guard + graph repair warnings)
and each training submission is a `refai.feedback` trace with a gemini:feedback llm run.

Video bytes are never sent to LangSmith, only the Gemini file name/MIME type. Prompts, observations,
decisions and trainee answers are sent.
"""
from __future__ import annotations

from typing import Any

from . import config  # noqa: F401  (loads .env before langsmith reads LANGSMITH_* from the environment)
from langsmith import traceable  # noqa: E402

__all__ = ["traceable", "dump", "drop", "llm_inputs", "llm_outputs", "file_outputs", "step_outputs"]


def dump(obj: Any) -> Any:
    """JSON-friendly view of pipeline objects (pydantic models, uploaded Gemini files, tuples)."""
    if hasattr(obj, "model_dump") and not _is_gemini_file(obj):
        return obj.model_dump(mode="json")
    if _is_gemini_file(obj):
        return _file_label(obj)
    if isinstance(obj, (list, tuple)):
        return [dump(x) for x in obj]
    if isinstance(obj, dict):
        return {k: dump(v) for k, v in obj.items()}
    return obj


def drop(*keys: str):
    """process_inputs factory: remove arguments that are not useful (or not serialisable) in a trace."""
    def _process(inputs: dict) -> dict:
        return {k: dump(v) for k, v in inputs.items() if k not in keys}
    return _process


def _is_gemini_file(obj: Any) -> bool:
    return hasattr(obj, "uri") and hasattr(obj, "mime_type") and hasattr(obj, "name")


def _file_label(f: Any) -> str:
    name = getattr(f, "display_name", None) or getattr(f, "name", "?")
    return f"[video file {name} · {getattr(f, 'mime_type', '?')}]"


def llm_inputs(inputs: dict) -> dict:
    """GeminiClient._call_model args -> chat-style messages LangSmith renders; videos become placeholders."""
    parts = [x if isinstance(x, str) else dump(x) for x in inputs.get("contents", [])]
    user = "\n".join(p if isinstance(p, str) else str(p) for p in parts)
    out = inputs.get("out")
    return {
        "messages": [{"role": "system", "content": inputs.get("system", "")}, {"role": "user", "content": user}],
        "response_schema": getattr(out, "__name__", str(out)),
        "temperature": inputs.get("temperature"),
    }


def llm_outputs(result: Any) -> dict:
    """(parsed, usage) -> parsed JSON + usage in the shape LangSmith uses for token counts.

    Mirrors langsmith.wrappers.wrap_gemini: output_tokens = answer tokens, thinking under details.reasoning.
    Output processors get None when the call raised (the error is recorded on the run separately).
    """
    if result is None:
        return {}
    parsed, usage = result
    input_tokens = usage.get("prompt_tokens") or 0
    output_tokens = usage.get("output_tokens") or 0
    thinking = usage.get("thinking_tokens") or 0
    meta: dict = {
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "total_tokens": usage.get("total_tokens") or input_tokens + output_tokens + thinking,
    }
    if thinking:
        meta["output_token_details"] = {"reasoning": thinking}
    return {"output": dump(parsed), "latency_s": usage.get("latency_s"), "usage_metadata": meta}


def file_outputs(f: Any) -> dict:
    if f is None:
        return {}
    return {"file": _file_label(f) if _is_gemini_file(f) else str(f)}


def step_outputs(result: Any) -> dict:
    """(parsed, usage) from a pipeline step -> just the parsed result (usage lives on the llm child run)."""
    if result is None:
        return {}
    parsed, _usage = result
    return {"output": dump(parsed)}
