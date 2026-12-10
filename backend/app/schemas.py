"""Shared data shapes.

The Decision vocabulary mirrors the SoccerNet MV-Foul labels (severity x action type) so the AI,
the trainee and (later) the expert label can be compared one-to-one.

Models whose names end in `Out` are what Gemini must return (sent as a JSON schema).
"""
from __future__ import annotations

from enum import Enum
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field


class Severity(str, Enum):
    NO_OFFENCE = "No Offence"
    OFFENCE_NO_CARD = "Offence + No Card"
    OFFENCE_YELLOW = "Offence + Yellow Card"
    OFFENCE_RED = "Offence + Red Card"
    INCONCLUSIVE = "Inconclusive"  # AI only


class ActionType(str, Enum):
    STANDING_TACKLE = "Standing Tackle"
    TACKLE = "Tackle"
    HOLDING = "Holding"
    PUSHING = "Pushing"
    CHALLENGE = "Challenge"
    DIVE = "Dive"
    HIGH_LEG = "High Leg"
    ELBOWING = "Elbowing"
    OTHER = "Other"


class Restart(str, Enum):
    PLAY_ON = "Play On"
    DIRECT_FREE_KICK = "Direct Free Kick"
    INDIRECT_FREE_KICK = "Indirect Free Kick"
    PENALTY_KICK = "Penalty Kick"
    UNKNOWN = "Unknown"


class FootageQuality(str, Enum):
    GOOD = "good"
    FAIR = "fair"
    POOR = "poor"


class Location(str, Enum):
    INSIDE_PENALTY_AREA = "inside_penalty_area"
    OUTSIDE_PENALTY_AREA = "outside_penalty_area"
    UNCLEAR = "unclear"


class NodeType(str, Enum):
    EVIDENCE = "evidence"
    RULE = "rule"
    INFERENCE = "inference"
    DECISION = "decision"


class Relation(str, Enum):
    SUPPORTS = "supports"
    CONTRADICTS = "contradicts"
    APPLIES_TO = "applies_to"
    LEADS_TO = "leads_to"


# ---------- Gemini call 1: perception (video -> neutral observations) ----------

class Observation(BaseModel):
    id: str = Field(description="Short id like 'o1'")
    timestamp_s: float = Field(description="Seconds from the start of the clip")
    view: int = Field(description="0-based index of the camera view this was seen in")
    description: str = Field(description="Factual, visible detail only. No verdict words.")


class PerceptionOut(BaseModel):
    incident_detected: bool
    incident_timestamp_s: float = Field(description="Seconds from clip start of the key moment")
    summary: str = Field(description="Neutral 1-2 sentence description of what happens. No ruling.")
    observations: list[Observation]
    location: Location
    footage_quality: FootageQuality
    limitations: str = Field(description="What the footage cannot show (angle, occlusion, resolution)")


# ---------- Gemini call 2: reasoning (observations + Laws -> decision + graph) ----------

class Decision(BaseModel):
    severity: Severity
    action_type: ActionType
    restart: Restart
    confidence: float = Field(description="0.0-1.0")
    review_recommended: bool
    explanation: str
    key_factors: list[str]
    cited_rules: list[str] = Field(description="Rule IDs from the provided Laws, e.g. 'L12.1'")


class GraphNode(BaseModel):
    id: str
    type: NodeType
    label: str = Field(description="At most 8 words")
    detail: str
    timestamp_s: Optional[float] = Field(description="Evidence nodes: seconds in clip; else null")
    view: Optional[int] = Field(description="Evidence nodes: camera view index; else null")
    rule_id: Optional[str] = Field(description="Rule nodes: a provided rule ID; else null")
    confidence: float = Field(description="0.0-1.0")


class GraphEdge(BaseModel):
    source: str
    target: str
    relation: Relation


class ReasoningGraph(BaseModel):
    nodes: list[GraphNode]
    edges: list[GraphEdge]


class ReasoningOut(BaseModel):
    decision: Decision
    graph: ReasoningGraph


# ---------- Gemini call 3: training feedback ----------

class FeedbackOut(BaseModel):
    assessment: str = Field(description="2-3 sentences: how the trainee's call compares with RefAI's")
    strengths: list[str]
    gaps: list[str] = Field(description="Important evidence or rules the trainee did not address")
    misconceptions: list[str] = Field(description="Incorrect rule interpretations, if any")
    rule_refs: list[str] = Field(description="Rule IDs the trainee should re-read")
    personalized_tip: str = Field(description="One tip that uses the trainee's history")
    score: int = Field(description="0-100 quality of the rationale")
    addressed_node_ids: list[str] = Field(description="Graph node ids the trainee's rationale covered")
    missed_node_ids: list[str] = Field(description="Important graph node ids the trainee missed")


# ---------- API request bodies ----------

class ProfileIn(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    email: str = Field(default="", max_length=254)
    soccer_level: str = Field(default="", max_length=80)
    use_case: str = Field(default="", max_length=120)
    role: str = Field(default="", max_length=80)
    team: str = Field(default="", max_length=120)
    bio: str = Field(default="", max_length=1000)
    password: str = Field(default="", max_length=256)


class ProfileLoginIn(BaseModel):
    email: str = Field(min_length=1, max_length=254)
    password: str = Field(min_length=1, max_length=256)


class ActionIn(BaseModel):
    action: str = Field(pattern="^(accept|more_review|reject)$")


class AttemptIn(BaseModel):
    profile_id: str
    severity: Severity
    action_type: ActionType
    restart: Restart = Restart.UNKNOWN
    rationale: str = Field(min_length=10, max_length=2000)


class SampleCaseIn(BaseModel):
    profile_id: str = Field(min_length=1, max_length=128)
    mode: str = Field(pattern="^(review|training)$")
    request_id: UUID
