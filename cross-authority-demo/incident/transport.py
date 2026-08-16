"""How a cross_authority_request is sent. The wire is swappable; the object is not."""

from __future__ import annotations

from typing import Any, Protocol


class Transport(Protocol):
    name: str

    def submit(self, request: dict[str, Any]) -> dict[str, Any]:
        """Deliver a request across an authority boundary. Returns a receipt."""


class FixtureTransport:
    """Replay a recorded delivery. Offline and deterministic — the default on purpose."""

    name = "fixture"

    def submit(self, request: dict[str, Any]) -> dict[str, Any]:
        return {
            "channel": "fixture",
            "delivered": True,
            "from_slug": request["from_slug"],
            "to_slug": request["to_slug"],
            "action_kind": request["action_kind"],
        }


class AgentCallTransport:
    """Stub. AgentCall is pre-production; a live dependency would break replay."""

    name = "agentcall"

    def submit(self, request: dict[str, Any]) -> dict[str, Any]:
        raise NotImplementedError(
            "AgentCall transport is a stub (pre-production: 6min relay, "
            "1 concurrent, 30/hour, 64KB). Default is --transport=fixture. "
            "https://agent-call.app/"
        )


def get_transport(name: str) -> Transport:
    if name == "fixture":
        return FixtureTransport()
    if name == "agentcall":
        return AgentCallTransport()
    raise ValueError(f"unknown transport: {name!r} (use fixture or agentcall)")
