"""Oak St tree-on-wire incident pack. See scenario.md."""

from activegraph.packs import Pack, PackPolicy

from incident.behaviors import BEHAVIORS
from incident.types import OBJECT_TYPES, RELATION_TYPES, IncidentSettings

pack = Pack(
    name="incident",
    version="0.1.0",
    description="Multi-org incident recovery. Not a general framework.",
    object_types=OBJECT_TYPES,
    relation_types=RELATION_TYPES,
    behaviors=BEHAVIORS,
    policies=[
        PackPolicy(name="deenergize_approval", requires_approval=("action",)),
    ],
    settings_schema=IncidentSettings,
)

__all__ = ["pack", "IncidentSettings"]
