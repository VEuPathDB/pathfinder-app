from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from assistant_core.graph.turn_state import PendingApproval
from langgraph.types import Command
from pydantic_ai.ui.vercel_ai.request_types import ToolApprovalResponded

from strategist.ai.graph import explore_node
from strategist.tests._support.explore_turns import (
    ExploreDoubles,
    explore_state,
    install_explore_doubles,
    run_explore,
    update_of,
)
from strategist.tests._support.priced_turns import (
    ASK,
    ASKED,
    REQUEST_COST,
    PricedPlay,
    read_call,
)


@pytest.fixture
def doubles(monkeypatch: pytest.MonkeyPatch) -> ExploreDoubles:
    return install_explore_doubles(monkeypatch)


@pytest.fixture
def played(monkeypatch: pytest.MonkeyPatch, doubles: ExploreDoubles) -> PricedPlay:
    del doubles
    play = PricedPlay()
    monkeypatch.setattr(
        explore_node, "resolve_explore_model_context", play.seat("function:played")
    )
    return play


def _parked(command: Command[Any]) -> PendingApproval:
    match update_of(command):
        case {"pending_approval": PendingApproval() as card}:
            return card
        case other:
            pytest.fail(f"the turn parked no card: {other!r}")


@pytest.mark.foreign_tool_names("the turn runs on a toolset of test reads")
async def test_the_total_rises_while_the_model_works(
    played: PricedPlay, doubles: ExploreDoubles
) -> None:
    played.steps = [read_call("read-1"), ASKED]
    state = explore_state("Find signal peptides")
    state.turn_markers.strategy_check_ran = True

    command = await run_explore(state)

    costs = [Decimal(c["data"]["costUsd"]) for c in doubles.of_type("data-turn-usage")]
    assert (played.requests, costs) == (
        3,
        [REQUEST_COST, 2 * REQUEST_COST, 3 * REQUEST_COST],
    )
    assert len(doubles.charges) == 3
    assert update_of(command)["turn_total_cost_usd"] == 3 * REQUEST_COST


@pytest.mark.foreign_tool_names("the turn runs on a toolset of test reads")
async def test_the_thread_spend_rises_with_each_request(
    played: PricedPlay, doubles: ExploreDoubles
) -> None:
    played.steps = [read_call("read-1"), ASKED]
    state = explore_state("Find signal peptides")
    state.turn_markers.strategy_check_ran = True

    await run_explore(state)

    costs = [Decimal(c["data"]["costUsd"]) for c in doubles.of_type("data-lead-usage")]
    assert costs == [REQUEST_COST, 2 * REQUEST_COST, 3 * REQUEST_COST]


@pytest.mark.foreign_tool_names("the turn runs on a toolset of test reads")
async def test_a_parked_card_is_charged_for_each_request_once(
    played: PricedPlay, doubles: ExploreDoubles
) -> None:
    played.steps = [read_call("read-1"), ASK]
    parking_state = explore_state("Read my papers")
    parking_state.turn_markers.strategy_check_ran = True
    parking = await run_explore(parking_state)
    card = _parked(parking)
    played.steps = [ASKED]
    resume_state = explore_state(
        "Read my papers",
        pending_approval=card,
        approval_responses={
            ASK.tool_call_id: ToolApprovalResponded(id="a-1", approved=True)
        },
    )
    resume_state.turn_markers.strategy_check_ran = True

    await run_explore(resume_state)

    assert (played.requests, len(doubles.charges)) == (4, 4)
    assert update_of(parking)["turn_total_cost_usd"] == 2 * REQUEST_COST
