"""Three orgs react to the graph. The boundary decision sits on the edge."""

from __future__ import annotations

from typing import Any

from activegraph.packs import behavior, relation_behavior

from incident.fixtures import (
    CITY_SLUG,
    DEENERGIZE,
    DEENERGIZE_WORK_SECONDS,
    DISPATCH,
    DUTY_OFFICER_DELAY_SECONDS,
    EVENT_CLASS,
    OBSERVATION_LAG_SECONDS,
    POLICY_TREE_ON_WIRE_DEENERGIZE,
    REMOVAL_WORK_SECONDS,
    REOPEN_CONFIRM_SECONDS,
    REPORT_TEXT,
    TASK_LAG_SECONDS,
    UTILITY_SLUG,
    CREW_DISPATCH_SECONDS,
    is_preapproved,
)
from incident.transport import get_transport
from incident.types import IncidentSettings


def _data(event: Any) -> dict[str, Any]:
    return event.payload["object"]["data"]


def _oid(event: Any) -> str:
    return event.payload["object"]["id"]


def _by_slug(view: Any, slug: str) -> Any:
    for obj in view.objects(type="org_authority"):
        if obj.data.get("slug") == slug:
            return obj
    return None


def _existing(view: Any, type_name: str, **equals: object) -> bool:
    for obj in view.objects(type=type_name):
        if all(obj.data.get(k) == v for k, v in equals.items()):
            return True
    return False


@behavior(
    name="city_observer",
    on=["object.created"],
    where={"object.type": "source"},
    creates=["observation"],
)
def city_observer(event: Any, graph: Any, ctx: Any) -> None:
    source_id = _oid(event)
    if _existing(ctx.view, "observation", source_ids=[source_id]):
        return
    obs = graph.add_object(
        "observation",
        {
            "text": _data(event).get("content") or REPORT_TEXT,
            "event_class": EVENT_CLASS,
            "category": "fact",
            "source_ids": [source_id],
            "t_plus_seconds": OBSERVATION_LAG_SECONDS,
            "actor": "city.observer",
        },
    )
    graph.add_relation(source_id, obs.id, "grounds")


@behavior(
    name="utility_dispatcher",
    on=["object.created"],
    where={"object.type": "observation"},
    creates=["task"],
)
def utility_dispatcher(event: Any, graph: Any, ctx: Any) -> None:
    data = _data(event)
    if data.get("event_class") != EVENT_CLASS:
        return
    obs_id = _oid(event)
    if _existing(ctx.view, "task", observation_id=obs_id):
        return
    utility = _by_slug(ctx.view, UTILITY_SLUG)
    city = _by_slug(ctx.view, CITY_SLUG)
    if utility is None or city is None:
        return
    task = graph.add_object(
        "task",
        {
            "title": "当該区間を de-energize する",
            "status": "open",
            "event_class": EVENT_CLASS,
            "action_kind": DEENERGIZE,
            "requester_id": utility.id,
            "target_authority_id": city.id,
            "observation_id": obs_id,
            "t_plus_seconds": TASK_LAG_SECONDS,
            "actor": "utility.dispatcher",
        },
    )
    graph.add_relation(obs_id, task.id, "produces")


@relation_behavior(
    "requests_approval_from",
    name="authority_boundary",
    on=["object.created"],
    where={"object.type": "task"},
    creates=["cross_authority_request", "action"],
)
def authority_boundary(relation: Any, event: Any, graph: Any, ctx: Any, *, settings: IncidentSettings) -> None:
    # Decision belongs on the edge: the standing utility→city relation, not either node.
    task = event.payload["object"]
    task_id = task["id"]
    task_data = task["data"]
    if task_data.get("requester_id") != relation.source:
        return
    if task_data.get("target_authority_id") != relation.target:
        return
    if _existing(ctx.view, "cross_authority_request", task_id=task_id):
        return

    city = graph.get_object(relation.target)
    if city is None:
        return
    event_class = task_data["event_class"]
    action_kind = task_data["action_kind"]
    preapproved = is_preapproved(city.data, event_class, action_kind)

    receipt = get_transport(settings.transport).submit(
        {
            "from_slug": UTILITY_SLUG,
            "to_slug": CITY_SLUG,
            "action_kind": action_kind,
            "event_class": event_class,
            "task_id": task_id,
        }
    )

    request_t = int(task_data["t_plus_seconds"])
    if preapproved:
        status = "auto_resolved"
        resolved_at: int | None = request_t
        resolved_by: str | None = "city.policy"
        action_t = request_t + DEENERGIZE_WORK_SECONDS
    else:
        status = "pending"
        resolved_at = None
        resolved_by = None
        action_t = request_t + DUTY_OFFICER_DELAY_SECONDS + DEENERGIZE_WORK_SECONDS

    request = graph.add_object(
        "cross_authority_request",
        {
            "from_slug": UTILITY_SLUG,
            "to_slug": CITY_SLUG,
            "action_kind": action_kind,
            "event_class": event_class,
            "task_id": task_id,
            "policy_name": POLICY_TREE_ON_WIRE_DEENERGIZE,
            "status": status,
            "t_plus_seconds": request_t,
            "resolved_at": resolved_at,
            "resolved_by": resolved_by,
            "receipt_channel": receipt.get("channel", settings.transport),
            "actor": "authority_boundary",
        },
    )
    graph.add_relation(task_id, request.id, "requests")
    graph.add_relation(request.id, city.id, "addressed_to")

    action_payload = {
        "kind": action_kind,
        "status": "done",
        "task_id": task_id,
        "t_plus_seconds": action_t,
        "actor": "utility.dispatcher",
    }
    if preapproved:
        action = graph.add_object("action", action_payload)
        graph.add_relation(action.id, task_id, "executes")
    else:
        ctx.propose_object(
            "action",
            action_payload,
            reason="city has not preapproved de-energize for tree_on_wire_contact",
        )


@behavior(
    name="city_duty_officer",
    on=["object.created"],
    where={"object.type": "action"},
)
def city_duty_officer(event: Any, graph: Any, ctx: Any) -> None:
    # approval.* events do not schedule behaviors (1.10.0). The gated
    # action landing is the observable city-side consequence of approve().
    if _data(event).get("kind") != DEENERGIZE:
        return
    task_id = _data(event).get("task_id")
    for req in ctx.view.objects(type="cross_authority_request"):
        if req.data.get("status") != "pending":
            continue
        if task_id and req.data.get("task_id") != task_id:
            continue
        graph.patch_object(
            req.id,
            {
                "status": "granted",
                "resolved_at": int(req.data["t_plus_seconds"]) + DUTY_OFFICER_DELAY_SECONDS,
                "resolved_by": "city.duty_officer",
            },
        )


@behavior(
    name="utility_link_execution",
    on=["object.created"],
    where={"object.type": "action"},
)
def utility_link_execution(event: Any, graph: Any, ctx: Any) -> None:
    data = _data(event)
    if data.get("kind") != DEENERGIZE:
        return
    task_id = data.get("task_id")
    if not task_id:
        return
    action_id = _oid(event)
    already = any(
        r.source == action_id and r.target == task_id
        for r in ctx.view.relations(type="executes")
    )
    if not already:
        graph.add_relation(action_id, task_id, "executes")


@behavior(
    name="contractor_crew",
    on=["object.created"],
    where={"object.type": "action"},
    creates=["action", "artifact"],
)
def contractor_crew(event: Any, graph: Any, ctx: Any) -> None:
    data = _data(event)
    kind = data.get("kind")
    t = int(data["t_plus_seconds"])
    if kind == DEENERGIZE:
        if _existing(ctx.view, "action", kind=DISPATCH):
            return
        graph.add_object(
            "action",
            {
                "kind": DISPATCH,
                "status": "done",
                "task_id": data.get("task_id") or "",
                "t_plus_seconds": t + CREW_DISPATCH_SECONDS,
                "actor": "contractor.crew",
            },
        )
        return
    if kind == DISPATCH:
        if _existing(ctx.view, "artifact", kind="photo"):
            return
        graph.add_object(
            "artifact",
            {
                "kind": "photo",
                "title": "倒木除去完了",
                "t_plus_seconds": t + REMOVAL_WORK_SECONDS,
                "actor": "contractor.crew",
            },
        )


@behavior(
    name="city_reopen",
    on=["object.created"],
    where={"object.type": "artifact"},
    creates=["evaluation"],
)
def city_reopen(event: Any, graph: Any, ctx: Any) -> None:
    data = _data(event)
    if data.get("kind") != "photo":
        return
    if _existing(ctx.view, "evaluation", judgment="road_reopened"):
        return
    obs = next(iter(ctx.view.objects(type="observation")), None)
    if obs is None:
        return
    ev = graph.add_object(
        "evaluation",
        {
            "subject_id": obs.id,
            "subject_type": "observation",
            "judgment": "road_reopened",
            "rationale": "交差点の通行が回復した",
            "t_plus_seconds": int(data["t_plus_seconds"]) + REOPEN_CONFIRM_SECONDS,
            "actor": "city.observer",
        },
    )
    graph.add_relation(ev.id, obs.id, "evaluates")


BEHAVIORS = [
    city_observer,
    utility_dispatcher,
    authority_boundary,
    city_duty_officer,
    utility_link_execution,
    contractor_crew,
    city_reopen,
]
