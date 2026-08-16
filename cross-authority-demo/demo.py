#!/usr/bin/env python3
"""Oak St tree-on-wire: one question, two runs, no API key."""

from __future__ import annotations

import argparse
import os
import tempfile
from typing import Any

from activegraph import FrozenClock, Graph, Runtime

from incident import IncidentSettings, pack
from incident.fixtures import (
    CITY_SLUG,
    CONTRACTOR_SLUG,
    REPORT_TEXT,
    SOURCE_LAG_SECONDS,
    UTILITY_SLUG,
    city_baseline_policy,
    city_preapproved_policy,
)
from incident.render import render_report


def _seed_authorities(graph: Graph) -> dict[str, str]:
    city = graph.add_object(
        "org_authority",
        {
            "slug": CITY_SLUG,
            "display_name": "市（道路管理者）",
            "can_approve_types": ["action"],
            **city_baseline_policy(),
        },
    )
    utility = graph.add_object(
        "org_authority",
        {
            "slug": UTILITY_SLUG,
            "display_name": "電力会社",
            "can_approve_types": [],
            "preapproved_event_classes": [],
            "preapproved_action_kinds": [],
        },
    )
    contractor = graph.add_object(
        "org_authority",
        {
            "slug": CONTRACTOR_SLUG,
            "display_name": "復旧業者",
            "can_approve_types": [],
            "preapproved_event_classes": [],
            "preapproved_action_kinds": [],
        },
    )
    graph.add_relation(utility.id, city.id, "requests_approval_from")
    return {"city": city.id, "utility": utility.id, "contractor": contractor.id}


def _fresh_runtime(db_path: str, transport: str) -> Runtime:
    if os.path.exists(db_path):
        os.remove(db_path)
    graph = Graph(clock=FrozenClock("2026-08-16T00:00:00Z"))
    rt = Runtime(
        graph,
        behaviors=[],
        persist_to=db_path,
        budget={"max_events": 400, "max_seconds": 30},
    )
    rt.load_pack(pack, settings=IncidentSettings(transport=transport))
    return rt


def _run_parent(db_path: str, transport: str) -> Runtime:
    rt = _fresh_runtime(db_path, transport)
    _seed_authorities(rt.graph)
    rt.graph.add_object(
        "source",
        {
            "kind": "citizen_report",
            "content": REPORT_TEXT,
            "t_plus_seconds": SOURCE_LAG_SECONDS,
            "actor": "city.observer",
        },
    )
    rt.run_until_idle()
    pending = list(rt.pending_approvals())
    if not pending:
        raise RuntimeError("baseline expected a pending de-energize approval")
    for pa in pending:
        rt.approve(pa.id, approved_by="city.duty_officer")
    rt.run_until_idle()
    rt.save_state()
    return rt


def _task_created_event(rt: Runtime) -> Any:
    return next(
        e
        for e in rt.graph.events
        if e.type == "object.created" and e.payload.get("object", {}).get("type") == "task"
    )


def _run_fork(parent: Runtime, transport: str) -> Runtime:
    task_evt = _task_created_event(parent)
    fork = parent.fork(at_event=task_evt.id, label="preapproved")
    fork.load_pack(pack, settings=IncidentSettings(transport=transport))
    city = next(o for o in fork.graph.all_objects() if o.data.get("slug") == CITY_SLUG)
    fork.graph.patch_object(city.id, city_preapproved_policy())
    fork.run_until_idle()
    fork.save_state()
    return fork


def run(transport: str = "fixture", db_path: str | None = None) -> str:
    if transport == "agentcall":
        from incident.transport import AgentCallTransport

        AgentCallTransport().submit({"from_slug": "utility", "to_slug": "city", "action_kind": "de-energize"})
    work = db_path or os.path.join(tempfile.gettempdir(), "cross_authority_demo.db")
    parent = _run_parent(work, transport)
    fork = _run_fork(parent, transport)
    return render_report(parent, fork)


def main() -> int:
    parser = argparse.ArgumentParser(description="Multi-org incident demo on ActiveGraph 1.10.0")
    parser.add_argument(
        "--transport",
        choices=("fixture", "agentcall"),
        default="fixture",
        help="fixture is the default (offline). agentcall is a stub.",
    )
    args = parser.parse_args()
    print(run(transport=args.transport))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
