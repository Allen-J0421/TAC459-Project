"""MV-Foul annotations -> gold labels in the app's vocabulary (app.schemas Severity / ActionType).

Mapping follows the official VARS loader (`label2vectormerge` in sn-mvfoul "VARS model/data_loader.py"):
- skipped there (here: gold_severity=None, borderline=True): Offence "" or "Between", or Severity "", "2.0", "4.0"
  on an offence. Dive is exempt: a borderline Dive becomes "Offence + No Card", exactly as VARS does.
- "No offence" (any severity) -> No Offence; Offence + 1.0 / 3.0 / 5.0 -> No Card / Yellow / Red.
- Action class "" or "Dont know" -> gold_action=None.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from app.schemas import ActionType, Severity

WORKSPACE = Path(__file__).resolve().parents[2]
MIN_CLIP_BYTES = 10_000
DEFAULT_ANNOTATIONS = WORKSPACE / "data" / "mvfoul" / "clips.nosync" / "test_720p" / "annotations.json"

SEVERITY_CODES = {
    "1.0": Severity.OFFENCE_NO_CARD.value,
    "3.0": Severity.OFFENCE_YELLOW.value,
    "5.0": Severity.OFFENCE_RED.value,
}
ACTIONS = {
    "Standing tackling": ActionType.STANDING_TACKLE.value,
    "Tackling": ActionType.TACKLE.value,
    "High leg": ActionType.HIGH_LEG.value,
    "Holding": ActionType.HOLDING.value,
    "Pushing": ActionType.PUSHING.value,
    "Challenge": ActionType.CHALLENGE.value,
    "Dive": ActionType.DIVE.value,
    "Elbowing": ActionType.ELBOWING.value,
}


@dataclass
class EvalItem:
    action_id: str
    views: list[dict]  # [{path, camera_type, replay_speed}] in annotation order (view 0 = live main camera)
    gold_severity: str | None
    gold_action: str | None
    gold_offence: bool | None  # None for "Between"
    borderline: bool
    meta: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


def map_severity(offence: str, severity: str, action_class: str) -> tuple[str | None, bool]:
    """Return (gold_severity, borderline)."""
    offence, severity = offence.strip(), severity.strip()
    if offence.lower() == "no offence":
        return Severity.NO_OFFENCE.value, False
    if action_class == "Dive":  # VARS rewrites borderline Dives instead of skipping them
        if offence in ("", "Between"):
            offence = "Offence"
        if severity in ("", "2.0", "4.0"):
            severity = "1.0"
    if offence != "Offence" or severity not in SEVERITY_CODES:
        return None, True
    return SEVERITY_CODES[severity], False


def map_offence(offence: str) -> bool | None:
    offence = offence.strip().lower()
    if offence == "offence":
        return True
    if offence == "no offence":
        return False
    return None  # "Between" or empty


def load_items(annotations_path: str | Path = DEFAULT_ANNOTATIONS) -> list[EvalItem]:
    path = Path(annotations_path)
    root = path.parent
    actions = json.loads(path.read_text(encoding="utf-8"))["Actions"]
    items = []
    for action_id in sorted(actions, key=int):
        a = actions[action_id]
        action_class = a.get("Action class", "").strip()
        gold_severity, borderline = map_severity(a.get("Offence", ""), a.get("Severity", ""), action_class)
        views, broken = [], []
        for i, clip in enumerate(a["Clips"]):
            clip_path = root / f"action_{action_id}" / f"clip_{i}.mp4"
            # 4 test clips ship as 262-byte stubs (actions 86, 96, 138, 236: clip_0); Gemini can't read them
            if clip_path.exists() and clip_path.stat().st_size < MIN_CLIP_BYTES:
                broken.append(i)
                continue
            views.append({
                "path": str(clip_path),
                "camera_type": clip.get("Camera type", ""),
                "replay_speed": clip.get("Replay speed"),
            })
        items.append(EvalItem(
            action_id=action_id,
            views=views,
            gold_severity=gold_severity,
            gold_action=ACTIONS.get(action_class),
            gold_offence=map_offence(a.get("Offence", "")),
            borderline=borderline,
            meta={
                "offence_raw": a.get("Offence", ""),
                "severity_raw": a.get("Severity", ""),
                "action_raw": action_class,
                "contact": a.get("Contact", ""),
                "bodypart": a.get("Bodypart", ""),
                "try_to_play": a.get("Try to play", ""),
                "touch_ball": a.get("Touch ball", ""),
                "handball": a.get("Handball", ""),
                "multiple_fouls": a.get("Multiple fouls", ""),
                "broken_views": broken,
            },
        ))
    return items
