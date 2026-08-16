"""Core 7 plus the two types this demo exists to introduce."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

from activegraph.packs import ObjectType, RelationType


class Source(BaseModel):
    kind: str
    content: str
    t_plus_seconds: int
    actor: str


class Observation(BaseModel):
    text: str
    event_class: str
    category: str = "fact"
    source_ids: list[str] = Field(default_factory=list)
    t_plus_seconds: int
    actor: str


class Task(BaseModel):
    title: str
    status: str = "open"
    event_class: str
    action_kind: str
    requester_id: str
    target_authority_id: str
    observation_id: str
    t_plus_seconds: int
    actor: str


class Action(BaseModel):
    kind: str
    status: str = "done"
    task_id: str
    t_plus_seconds: int
    actor: str


class Artifact(BaseModel):
    kind: str
    title: str
    t_plus_seconds: int
    actor: str


class Evaluation(BaseModel):
    subject_id: str
    subject_type: str
    judgment: str
    rationale: str = ""
    t_plus_seconds: int
    actor: str


class OrgAuthority(BaseModel):
    slug: str
    display_name: str
    can_approve_types: list[str] = Field(default_factory=list)
    preapproved_event_classes: list[str] = Field(default_factory=list)
    preapproved_action_kinds: list[str] = Field(default_factory=list)


class CrossAuthorityRequest(BaseModel):
    from_slug: str
    to_slug: str
    action_kind: str
    event_class: str
    task_id: str
    policy_name: str
    status: Literal["pending", "granted", "auto_resolved"]
    t_plus_seconds: int
    resolved_at: Optional[int] = None
    resolved_by: Optional[str] = None
    receipt_channel: str = "fixture"
    actor: str = "authority_boundary"


class IncidentSettings(BaseModel):
    transport: Literal["fixture", "agentcall"] = "fixture"


OBJECT_TYPES = [
    ObjectType(name="source", schema=Source),
    ObjectType(name="observation", schema=Observation),
    ObjectType(name="task", schema=Task),
    ObjectType(name="action", schema=Action),
    ObjectType(name="artifact", schema=Artifact),
    ObjectType(name="evaluation", schema=Evaluation),
    ObjectType(name="org_authority", schema=OrgAuthority),
    ObjectType(
        name="cross_authority_request",
        schema=CrossAuthorityRequest,
        description="A request that crosses an org_authority boundary.",
    ),
]

RELATION_TYPES = [
    RelationType(name="grounds", source_types=("source",), target_types=("observation",)),
    RelationType(name="produces", source_types=("observation",), target_types=("task",)),
    RelationType(
        name="requests_approval_from",
        source_types=("org_authority",),
        target_types=("org_authority",),
        description="Standing edge. Boundary logic lives here, not on either node.",
    ),
    RelationType(
        name="requests",
        source_types=("task",),
        target_types=("cross_authority_request",),
    ),
    RelationType(
        name="addressed_to",
        source_types=("cross_authority_request",),
        target_types=("org_authority",),
    ),
    RelationType(name="executes", source_types=("action",), target_types=("task",)),
    RelationType(
        name="evaluates",
        source_types=("evaluation",),
        target_types=("observation",),
    ),
]
