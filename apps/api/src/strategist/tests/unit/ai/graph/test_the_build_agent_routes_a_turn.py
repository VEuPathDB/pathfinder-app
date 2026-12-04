from __future__ import annotations

from uuid import uuid4

import pytest
from assistant_core.graph.turn_state import DurableTaskResult

from strategist.ai.graph.route_node import route_turn_node
from strategist.tests._support.explore_turns import update_of
from strategist.tests.unit.ai.graph._route_turns import (
    RouteTurn,
    answer,
    approval,
    durable,
    refusing_decisions,
    runtime,
    state,
    turn,
)

__all__ = ["refusing_decisions", "turn"]

TASK = uuid4()


@pytest.mark.usefixtures("turn", "refusing_decisions")
async def test_a_build_turn_of_a_single_agent_thread_goes_to_the_single_agent() -> None:
    command = await route_turn_node(state("build", "m"), runtime("single"))
    assert (command.goto, update_of(command)["build_agent"]) == ("single", "single")


@pytest.mark.usefixtures("turn", "refusing_decisions")
async def test_an_explore_turn_of_a_single_agent_thread_goes_to_explore() -> None:
    command = await route_turn_node(state("explore", "m"), runtime("single"))
    assert (command.goto, update_of(command)["build_agent"]) == ("explore", "single")


@pytest.mark.usefixtures("turn")
async def test_auto_sends_a_build_of_a_single_agent_thread_to_the_single_agent() -> (
    None
):
    command = await route_turn_node(
        state("auto", "Build it [[arc:build-journey]]"), runtime("single")
    )
    assert command.goto == "single"


@pytest.mark.usefixtures("turn", "refusing_decisions")
async def test_a_build_turn_of_a_pipeline_thread_goes_to_the_lead() -> None:
    command = await route_turn_node(state("build", "m"), runtime("pipeline"))
    assert (command.goto, update_of(command)["build_agent"]) == ("lead", "pipeline")


@pytest.mark.usefixtures("refusing_decisions")
async def test_an_answered_card_of_the_single_agent_resumes_the_single_agent(
    turn: RouteTurn,
) -> None:
    card = approval(phase="single", tool_name="clear_strategy")
    answered = state("auto", pending_approval=card, approval_responses=answer(card))
    command = await route_turn_node(answered, runtime("single"))
    assert (command.goto, update_of(command), turn.chunks()) == (
        "single",
        {"mode": "build", "build_agent": "single"},
        [],
    )


@pytest.mark.usefixtures("turn", "refusing_decisions")
async def test_a_completion_turn_of_the_single_agent_returns_to_it() -> None:
    finished = state(
        "auto",
        pending_durable_call=durable(phase="single", task=TASK),
        durable_result=DurableTaskResult(task_id=TASK, status="success"),
    )
    assert (await route_turn_node(finished, runtime("single"))).goto == "single"
