"""Gemini call 2 (text only): observations + Law text -> Decision + ReasoningGraph."""
from __future__ import annotations

import json
from pathlib import Path

from ..config import settings
from ..rules_loader import RuleBook
from ..schemas import PerceptionOut, ReasoningOut
from ..tracing import drop, step_outputs, traceable
from . import mock

PROMPT = (Path(__file__).resolve().parents[1] / "prompts" / "reasoning.md").read_text(encoding="utf-8")


def build_input(perception: PerceptionOut, description: str, book: RuleBook) -> str:
    if book.grounded:
        laws = book.prompt_context(settings.rule_ids)
        allowed = ", ".join(sorted(book.valid_ids()))
        rules_block = f"LAWS OF THE GAME (cite only these IDs: {allowed})\n\n{laws}"
    else:
        rules_block = "NO RULE TEXT IS LOADED. Use your knowledge of the IFAB Laws and cite law-level IDs only (e.g. L12)."
    return (
        f"{rules_block}\n\n"
        f"REFEREE DESCRIPTION: {description.strip() or '(none)'}\n\n"
        f"OBSERVATIONS (from the video):\n{json.dumps(perception.model_dump(mode='json'), indent=1)}"
    )


@traceable(name="reasoning", process_inputs=drop("client", "book"), process_outputs=step_outputs)
def run(client, perception: PerceptionOut, description: str, book: RuleBook) -> tuple[ReasoningOut, dict]:
    if client is None:
        return mock.reasoning(perception, book), mock.usage("reasoning")
    return client.generate(call="reasoning", contents=[build_input(perception, description, book)],
                           out=ReasoningOut, system=PROMPT)
