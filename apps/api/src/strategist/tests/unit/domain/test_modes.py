from __future__ import annotations

from strategist.domain.modes import (
    EXPLORE_PHASE,
    PARKED_PHASES,
    PLAN_EXECUTE_PHASE,
    SINGLE_PHASE,
    route_of_parked_phase,
)


def test_every_park_returns_to_build() -> None:
    assert route_of_parked_phase(EXPLORE_PHASE) == "build"
    assert route_of_parked_phase(SINGLE_PHASE) == "build"
    assert route_of_parked_phase(PLAN_EXECUTE_PHASE) == "build"


def test_only_the_explore_and_single_agents_park() -> None:
    assert {"explore", "single", "plan_execute"} == PARKED_PHASES
