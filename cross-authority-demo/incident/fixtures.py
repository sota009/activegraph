"""Scenario constants. Times are t_plus_seconds from the first report."""

from __future__ import annotations

from typing import Final

EVENT_CLASS: Final = "tree_on_wire_contact"
DEENERGIZE: Final = "de-energize"
DISPATCH: Final = "dispatch"

SOURCE_LAG_SECONDS: Final = 0
OBSERVATION_LAG_SECONDS: Final = 60
TASK_LAG_SECONDS: Final = 120
DUTY_OFFICER_DELAY_SECONDS: Final = 2220
DEENERGIZE_WORK_SECONDS: Final = 120
CREW_DISPATCH_SECONDS: Final = 180
REMOVAL_WORK_SECONDS: Final = 4440
REOPEN_CONFIRM_SECONDS: Final = 420

REPORT_TEXT: Final = (
    "Oak St と 3rd の交差点、倒木、電線に接触、通行不可"
)

CITY_SLUG: Final = "city"
UTILITY_SLUG: Final = "utility"
CONTRACTOR_SLUG: Final = "contractor"

POLICY_TREE_ON_WIRE_DEENERGIZE: Final = "tree_on_wire_deenergize"


def is_preapproved(authority_data: dict[str, object], event_class: str, action_kind: str) -> bool:
    classes = authority_data.get("preapproved_event_classes") or []
    kinds = authority_data.get("preapproved_action_kinds") or []
    return event_class in classes and action_kind in kinds


def city_baseline_policy() -> dict[str, list[str]]:
    return {"preapproved_event_classes": [], "preapproved_action_kinds": []}


def city_preapproved_policy() -> dict[str, list[str]]:
    return {
        "preapproved_event_classes": [EVENT_CLASS],
        "preapproved_action_kinds": [DEENERGIZE],
    }
