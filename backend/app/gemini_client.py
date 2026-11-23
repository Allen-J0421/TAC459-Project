"""Thin wrapper around the google-genai SDK: video upload + JSON-schema-constrained generation.

Every call returns a usage record (tokens, latency) so cost can be tracked per case.
"""
from __future__ import annotations

import copy
import logging
import mimetypes
import time
from pathlib import Path
from typing import Any, TypeVar

from pydantic import BaseModel

from .config import settings
from .tracing import file_outputs, llm_inputs, llm_outputs, traceable

log = logging.getLogger("refai.gemini")
T = TypeVar("T", bound=BaseModel)

_DROP_KEYS = {"title", "default"}


def json_schema_for(model: type[BaseModel]) -> dict[str, Any]:
    """Pydantic JSON schema with $refs inlined and keys Gemini doesn't need removed."""
    schema = model.model_json_schema()
    defs = schema.pop("$defs", {})

    def resolve(node: Any) -> Any:
        if isinstance(node, dict):
            if "$ref" in node:
                target = defs[node["$ref"].split("/")[-1]]
                return resolve(copy.deepcopy(target))
            return {k: resolve(v) for k, v in node.items() if k not in _DROP_KEYS}
        if isinstance(node, list):
            return [resolve(v) for v in node]
        return node

    return resolve(schema)


def _strip_fences(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else ""
        if text.rstrip().endswith("```"):
            text = text.rstrip()[:-3]
    return text.strip()


class GeminiClient:
    def __init__(self) -> None:
        if not settings.gemini_api_key:
            raise RuntimeError("GEMINI_API_KEY is not set (or set MOCK_GEMINI=1 for local UI development).")
        from google import genai  # imported lazily so tests/mock mode don't need credentials

        self._genai = genai
        self.client = genai.Client(api_key=settings.gemini_api_key)
        self.model = settings.gemini_model

    # ---- files ----
    @traceable(run_type="tool", name="gemini.upload_video", process_outputs=file_outputs)
    def upload_video(self, path: str | Path, timeout_s: float = 180) -> Any:
        mime = mimetypes.guess_type(str(path))[0] or "video/mp4"
        f = self.client.files.upload(file=str(path), config={"mime_type": mime})
        start = time.time()
        while getattr(f.state, "name", str(f.state)) == "PROCESSING":
            if time.time() - start > timeout_s:
                raise TimeoutError(f"Gemini file processing timed out for {Path(path).name}")
            time.sleep(2)
            f = self.client.files.get(name=f.name)
        if getattr(f.state, "name", str(f.state)) == "FAILED":
            raise RuntimeError(f"Gemini could not process video {Path(path).name}")
        return f

    def delete_file(self, f: Any) -> None:
        try:
            self.client.files.delete(name=f.name)
        except Exception:  # best effort; files also expire on their own
            log.warning("could not delete uploaded file %s", getattr(f, "name", f))

    # ---- generation ----
    def generate(self, *, call: str, contents: list[Any], out: type[T], system: str,
                 temperature: float | None = None) -> tuple[T, dict]:
        # One LangSmith llm run per call, named after the pipeline step (no-op when tracing is off).
        return self._call_model(call=call, contents=contents, out=out, system=system, temperature=temperature,
                                langsmith_extra={"name": f"gemini:{call}", "metadata": {"ls_model_name": self.model}})

    @traceable(run_type="llm", metadata={"ls_provider": "google", "ls_model_type": "chat"},
               process_inputs=llm_inputs, process_outputs=llm_outputs)
    def _call_model(self, *, call: str, contents: list[Any], out: type[T], system: str,
                    temperature: float | None = None) -> tuple[T, dict]:
        from google.genai import types

        # temperature=None keeps the model default (1.0); Google advises against lowering it for Gemini 3+.
        config = types.GenerateContentConfig(
            system_instruction=system,
            temperature=temperature,
            response_mime_type="application/json",
            response_json_schema=json_schema_for(out),
        )
        t0 = time.time()
        resp = self.client.models.generate_content(model=self.model, contents=contents, config=config)
        latency = round(time.time() - t0, 2)
        um = resp.usage_metadata
        usage = {
            "call": call,
            "model": self.model,
            "prompt_tokens": getattr(um, "prompt_token_count", None),
            "output_tokens": getattr(um, "candidates_token_count", None),
            "thinking_tokens": getattr(um, "thoughts_token_count", None),
            "total_tokens": getattr(um, "total_token_count", None),
            "latency_s": latency,
        }
        log.info("gemini %s usage=%s", call, usage)
        text = resp.text or ""
        try:
            return out.model_validate_json(_strip_fences(text)), usage
        except Exception as exc:
            raise RuntimeError(f"Gemini returned output that does not match the {out.__name__} schema: {exc}") from exc
