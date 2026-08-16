"""The demo is worthless if it is not byte-stable."""

from __future__ import annotations

from pathlib import Path

from incident.fixtures import DUTY_OFFICER_DELAY_SECONDS
from incident.render import _eval_t, _request, _wait_seconds

from demo import run


def test_demo_is_deterministic(tmp_path: Path) -> None:
    a = run(db_path=str(tmp_path / "a.db"))
    b = run(db_path=str(tmp_path / "b.db"))
    assert a == b
    assert "=== TIMELINE (baseline) ===" in a
    assert "=== FORK DIFF ===" in a
    assert "承認要求" in a
    assert "auto_resolved" in a


def test_recovery_delta_comes_from_the_log(tmp_path: Path) -> None:
    from activegraph import Runtime

    from demo import _run_fork, _run_parent

    parent = _run_parent(str(tmp_path / "p.db"), "fixture")
    fork = _run_fork(parent, "fixture")
    preq = _request(parent)
    freq = _request(fork)
    assert preq is not None and freq is not None
    assert preq.data["status"] == "granted"
    assert freq.data["status"] == "auto_resolved"
    assert _wait_seconds(preq) == DUTY_OFFICER_DELAY_SECONDS
    assert _wait_seconds(freq) == 0
    assert _eval_t(parent) is not None and _eval_t(fork) is not None
    assert _eval_t(parent) - _eval_t(fork) == DUTY_OFFICER_DELAY_SECONDS
    assert isinstance(parent, Runtime)
