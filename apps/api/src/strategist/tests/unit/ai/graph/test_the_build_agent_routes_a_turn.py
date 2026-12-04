from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

import pytest
from assistant_core.graph.turn_state import DurableTaskResult
from langgraph.types import Command

from strategist.ai.graph import route_node
from strategist.ai.graph.read_ahead import ReadAhead
from strategist.ai.graph.route_node import route_turn_node
from strategist.ai.graph.state import PipelineState, StrategyDomainState
from strategist.ai.lead.message_intent import flagged_intent
from strategist.domain.follow_ups import ClickedRow
from strategist.domain.message_reading import MessageFlags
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
MESSAGE = UUID(int=11)


@pytest.mark.usefixtures("turn", "refusing_decisions")
async def test_a_build_turn_of_a_single_agent_thread_goes_to_the_single_agent() -> None:
    command = await route_turn_node(state("build", "m"), runtime("single"))
    assert command.goto == "single"


@pytest.mark.usefixtures("turn", "refusing_decisions")
async def test_an_explore_turn_of_a_single_agent_thread_goes_to_explore() -> None:
    command = await route_turn_node(state("explore", "m"), runtime("single"))
    assert command.goto == "explore"


@pytest.mark.usefixtures("turn", "reads")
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
    assert command.goto == "lead"


@pytest.mark.usefixtures("refusing_decisions")
async def test_an_answered_card_of_the_single_agent_resumes_the_single_agent(
    turn: RouteTurn,
) -> None:
    card = approval(phase="single", tool_name="clear_strategy")
    answered = state("auto", pending_approval=card, approval_responses=answer(card))
    command = await route_turn_node(answered, runtime("single"))
    assert (command.goto, update_of(command), turn.chunks()) == (
        "single",
        {"mode": "build"},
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


def _clicked(message_id: UUID, *, clicked_on: UUID) -> PipelineState:
    return state(
        "explore",
        "Keep those expressed in blood stages",
        user_message_id=message_id,
        clicked_row=ClickedRow(row_id="r1", message_id=clicked_on),
    )


@pytest.mark.usefixtures("refusing_decisions")
async def test_a_click_on_a_single_agent_thread_applies_the_row_first(
    turn: RouteTurn,
) -> None:
    clicked = _clicked(MESSAGE, clicked_on=MESSAGE)
    command = await route_turn_node(clicked, runtime("single"))
    update = update_of(command)
    assert (command.goto, update["mode"], update["domain"]) == (
        "apply_row",
        "build",
        clicked.domain,
    )
    assert [c["data"] for c in turn.chunks()] == [{"route": "build"}]


@pytest.mark.usefixtures("turn", "refusing_decisions")
async def test_a_click_on_a_pipeline_thread_routes_as_a_typed_message() -> None:
    command = await route_turn_node(
        _clicked(MESSAGE, clicked_on=MESSAGE), runtime("pipeline")
    )
    assert command.goto == "explore"


@pytest.mark.usefixtures("turn", "refusing_decisions")
async def test_a_click_an_earlier_message_carried_is_not_applied_again() -> None:
    command = await route_turn_node(
        _clicked(MESSAGE, clicked_on=uuid4()), runtime("single")
    )
    assert command.goto == "explore"


@pytest.mark.usefixtures("refusing_decisions")
async def test_a_click_over_a_parked_card_answers_the_card_and_applies_no_row(
    turn: RouteTurn,
) -> None:
    card = approval(phase="single", tool_name="consult_user")
    clicked = _clicked(MESSAGE, clicked_on=MESSAGE).model_copy(
        update={"pending_approval": card}
    )
    command = await route_turn_node(clicked, runtime("single"))
    assert (command.goto, update_of(command), turn.chunks()) == (
        "single",
        {"mode": "build"},
        [],
    )


_INTENT = flagged_intent(MessageFlags())
_FLAGS = ReadAhead(route="explore", fingerprint="flags", intent=_INTENT)


@pytest.fixture
def reads(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    asked: list[str] = []

    async def _reader(*_args: object, **_kwargs: object) -> ReadAhead:
        asked.append("reader")
        return ReadAhead(route="build", fingerprint="", intent=_INTENT)

    async def _flags(*_args: object) -> ReadAhead:
        asked.append("flags")
        return _FLAGS

    monkeypatch.setattr(route_node, "read_ahead", _reader)
    monkeypatch.setattr(route_node, "read_the_flags", _flags)
    return asked


def _read_ahead(command: Command[Any]) -> ReadAhead | None:
    domain: StrategyDomainState = update_of(command)["domain"]
    return domain.turn_markers.read_ahead


@pytest.mark.usefixtures("turn", "refusing_decisions")
async def test_a_build_turn_of_a_single_agent_thread_reads_only_the_flags(
    reads: list[str],
) -> None:
    command = await route_turn_node(state("build", "m"), runtime("single"))

    assert (command.goto, reads, _read_ahead(command)) == (
        "single",
        ["flags"],
        _FLAGS,
    )


@pytest.mark.usefixtures("turn")
async def test_auto_reads_only_the_flags_beside_a_single_agent_build(
    reads: list[str],
) -> None:
    command = await route_turn_node(
        state("auto", "Build it [[arc:build-journey]]"), runtime("single")
    )

    assert (command.goto, reads, _read_ahead(command)) == (
        "single",
        ["flags"],
        _FLAGS,
    )


@pytest.mark.usefixtures("turn", "refusing_decisions")
async def test_a_build_turn_of_a_pipeline_thread_reads_nothing_ahead(
    reads: list[str],
) -> None:
    command = await route_turn_node(state("build", "m"), runtime("pipeline"))

    assert (command.goto, reads, _read_ahead(command)) == ("lead", [], None)
