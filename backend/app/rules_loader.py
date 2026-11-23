"""Loads the Laws of the Game from rules/laws/*.md (format documented in rules/laws/README.md).

No retrieval: the selected Laws are pasted into the reasoning prompt with their IDs, and the set
of loaded IDs is what the citation guard accepts.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

LAW_ID = re.compile(r"^L\d{1,2}$")
SECTION_HEADING = re.compile(r"^##\s+(L\d{1,2}(?:\.\d+)+)\s*(?:[-–—:]\s*)?(.*)$")


@dataclass
class Section:
    id: str
    title: str
    text: str


@dataclass
class Law:
    id: str
    title: str
    intro: str
    sections: list[Section] = field(default_factory=list)
    path: str = ""
    markdown: str = ""


@dataclass
class RuleBook:
    laws: dict[str, Law] = field(default_factory=dict)

    @property
    def grounded(self) -> bool:
        return bool(self.laws)

    def valid_ids(self) -> set[str]:
        ids = set(self.laws)
        for law in self.laws.values():
            ids.update(s.id for s in law.sections)
        return ids

    def select(self, law_ids: list[str]) -> list[Law]:
        chosen = [self.laws[i] for i in law_ids if i in self.laws]
        return chosen or list(self.laws.values())

    def text_for(self, rule_id: str) -> str | None:
        law = self.laws.get(rule_id.split(".")[0])
        if law is None:
            return None
        if rule_id == law.id:
            return law.intro or "\n\n".join(f"{s.id} {s.title}" for s in law.sections)
        for s in law.sections:
            if s.id == rule_id:
                return s.text
        return None

    def title_for(self, rule_id: str) -> str | None:
        law = self.laws.get(rule_id.split(".")[0])
        if law is None:
            return None
        if rule_id == law.id:
            return f"Law {law.id[1:]} – {law.title}"
        for s in law.sections:
            if s.id == rule_id:
                return f"{s.id} {s.title}".strip()
        return None

    def prompt_context(self, law_ids: list[str]) -> str:
        parts = []
        for law in self.select(law_ids):
            parts.append(f"### [{law.id}] Law {law.id[1:]} – {law.title}")
            if law.intro:
                parts.append(law.intro)
            for s in law.sections:
                parts.append(f"[{s.id}] {s.title}\n{s.text}")
        return "\n\n".join(parts)


def _front_matter(text: str) -> tuple[dict[str, str], str]:
    if not text.startswith("---"):
        return {}, text
    end = text.find("\n---", 3)
    if end == -1:
        return {}, text
    meta = {}
    for line in text[3:end].strip().splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip().strip("'\"")
    return meta, text[end + 4:].lstrip("\n")


def parse_law(path: Path) -> Law | None:
    raw = path.read_text(encoding="utf-8")
    meta, body = _front_matter(raw)
    law_id = meta.get("id", "")
    if not LAW_ID.match(law_id):
        return None
    law = Law(id=law_id, title=meta.get("title", law_id), intro="", path=str(path), markdown=body)
    intro_lines: list[str] = []
    current: Section | None = None
    buf: list[str] = []
    for line in body.splitlines():
        m = SECTION_HEADING.match(line)
        if m and m.group(1).split(".")[0] == law_id:
            if current:
                current.text = "\n".join(buf).strip()
                law.sections.append(current)
            current, buf = Section(id=m.group(1), title=m.group(2).strip(), text=""), []
        elif current is None:
            if not line.startswith("# "):  # skip the H1 title
                intro_lines.append(line)
        else:
            buf.append(line)
    if current:
        current.text = "\n".join(buf).strip()
        law.sections.append(current)
    law.intro = "\n".join(intro_lines).strip()
    return law


def load_rulebook(rules_dir: Path) -> RuleBook:
    book = RuleBook()
    if not rules_dir.is_dir():
        return book
    for path in sorted(rules_dir.glob("*.md")):
        if path.name.lower() == "readme.md" or path.name.startswith("_"):
            continue
        law = parse_law(path)
        if law:
            book.laws[law.id] = law
    return book
