from __future__ import annotations

from uuid import UUID, uuid4

import pytest
from assistant_core.graph.turn_state import DurableTaskResult

from strategist.ai.graph import route_node
from strategist.ai.graph.route_node import parked_route, route_turn_node
from strategist.ai.graph.state import PipelineState, StrategyDomainState
from strategist.domain.follow_ups import (
    BUILD_OPENING,
    ClickedRow,
    FollowUpRow,
    FollowUpRows,
)
from strategist.domain.modes import EXPLORE_PHASE, SINGLE_PHASE
from strategist.tests._support.explore_turns import update_of
from strategist.tests.unit.ai.graph._route_turns import (
    RouteTurn,
    answer,
    approval,
    durable,
    runtime,
    state,
    turn,
)

__all__ = ["turn"]

TASK = uuid4()
MESSAGE = UUID(int=11)


@pytest.fixture(autouse=True)
def _no_flags(monkeypatch: pytest.MonkeyPatch) -> None:
    async def _flags(*_args: object) -> bool:
        return False

    monkeypatch.setattr(route_node, "read_off_topic", _flags)


@pytest.mark.parametrize("mode", ["auto", "explore", "build"])
@pytest.mark.usefixtures("turn")
async def test_every_mode_routes_new_turns_to_the_single_agent(mode: str) -> None:
    command = await route_turn_node(state(mode, "m"), runtime())

    assert (command.goto, update_of(command)["mode"]) == ("single", "build")


@pytest.mark.usefixtures("turn")
async def test_an_empty_message_routes_to_the_single_agent() -> None:
    assert (await route_turn_node(state("auto", ""), runtime())).goto == "single"


@pytest.mark.parametrize("phase", [EXPLORE_PHASE, SINGLE_PHASE])
@pytest.mark.usefixtures("turn")
async def test_a_completion_turn_routes_to_the_single_agent(phase: str) -> None:
    finished = state(
        "build",
        pending_durable_call=durable(phase=phase, task=TASK),
        durable_result=DurableTaskResult(task_id=TASK, status="success"),
    )
    assert (await route_turn_node(finished, runtime())).goto == "single"


def _clicked(mode: str, row: FollowUpRow) -> PipelineState:
    return state(
        mode,
        row.label,
        user_message_id=MESSAGE,
        clicked_row=ClickedRow(row_id=row.id, message_id=MESSAGE),
        domain=StrategyDomainState(follow_ups=FollowUpRows().replaced_by([row])),
    )


async def test_a_clicked_question_row_routes_to_single_and_drops_the_row(
    turn: RouteTurn,
) -> None:
    row = FollowUpRow(id="r1", label="Which stage expresses them?", kind="ask")

    command = await route_turn_node(_clicked("build", row), runtime())

    update = update_of(command)
    assert (command.goto, update["mode"], update["clicked_row"]) == (
        "single",
        "build",
        None,
    )
    assert update["domain"].follow_ups.rows == ()
    assert turn.chunks() == []


async def test_a_clicked_build_row_is_applied_before_single(turn: RouteTurn) -> None:
    row = FollowUpRow(
        id="r1", label=f"{BUILD_OPENING}Kinases", kind="build", reading="Kinases"
    )

    command = await route_turn_node(_clicked("explore", row), runtime())

    assert (command.goto, update_of(command)["mode"]) == ("apply_row", "build")
    assert turn.chunks() == []


async def test_a_click_on_a_row_no_longer_offered_routes_as_a_typed_message(
    turn: RouteTurn,
) -> None:
    gone = FollowUpRow(id="r9", label="Which stage expresses them?", kind="ask")
    clicked = _clicked("explore", gone).model_copy(
        update={"domain": StrategyDomainState()}
    )

    command = await route_turn_node(clicked, runtime())

    update = update_of(command)
    assert (command.goto, update["mode"], update["clicked_row"]) == (
        "single",
        "build",
        None,
    )
    assert turn.chunks() == []


@pytest.mark.usefixtures("turn")
@pytest.mark.parametrize(
    ("mode", "label"),
    [
        ("build", "Narrow to secreted genes"),
        ("auto", "Talk it through [[arc:explore]]"),
        ("auto", "Build it [[arc:single-build]]"),
    ],
)
async def test_a_gone_row_routes_to_single(mode: str, label: str) -> None:
    gone = FollowUpRow(
        id="r9",
        label=label,
        kind="remove_step",
        target_step_id="a",
        action_words="Drop a",
        target_revision="rev-a",
    )
    clicked = _clicked(mode, gone).model_copy(update={"domain": StrategyDomainState()})

    command = await route_turn_node(clicked, runtime())

    assert (command.goto, update_of(command)["clicked_row"]) == ("single", None)


async def test_a_typed_message_over_a_single_agent_card_goes_to_it(
    turn: RouteTurn,
) -> None:
    card = approval(phase="single", tool_name="consult_user")
    typed = state("explore", "Something else", pending_approval=card)
    command = await route_turn_node(typed, runtime())
    assert (command.goto, update_of(command), turn.chunks()) == (
        "single",
        {"mode": "build"},
        [],
    )


@pytest.mark.parametrize("phase", [EXPLORE_PHASE, SINGLE_PHASE])
async def test_an_answered_card_resumes_single(turn: RouteTurn, phase: str) -> None:
    card = approval(phase=phase)
    answered = state("build", pending_approval=card, approval_responses=answer(card))
    command = await route_turn_node(answered, runtime())
    assert (command.goto, update_of(command), turn.chunks()) == (
        "single",
        {"mode": "build"},
        [],
    )


async def test_a_typed_message_over_an_explore_card_clears_it_and_goes_to_single(
    turn: RouteTurn,
) -> None:
    typed = state(
        "build", "Something else", pending_approval=approval(phase=EXPLORE_PHASE)
    )
    command = await route_turn_node(typed, runtime())
    assert (command.goto, update_of(command)["pending_approval"]) == ("single", None)
    assert turn.chunks() == []


def test_a_task_still_running_parks_no_route() -> None:
    running = state(
        "auto", "m", pending_durable_call=durable(phase="single", task=TASK)
    )
    assert [parked_route(running)] == [None]


async def test_a_new_turn_writes_no_route_part(turn: RouteTurn) -> None:
    command = await route_turn_node(state("explore", "m"), runtime())
    assert update_of(command)["mode"] == "build"
    assert [c for c in turn.chunks() if c["type"] == "data-turn-route"] == []


async def test_a_resume_writes_no_route_part(turn: RouteTurn) -> None:
    card = approval(phase="single")
    command = await route_turn_node(
        state("auto", pending_approval=card, approval_responses=answer(card)),
        runtime(),
    )
    assert (update_of(command)["mode"], turn.chunks()) == ("build", [])
