from __future__ import annotations

from uuid import uuid4

import pytest

from strategist.ai.graph.turn_records import CountsAtArrival
from strategist.domain.follow_ups import ClickedRow
from strategist.tests._support.explore_turns import ExploreDoubles
from strategist.tests.unit.ai._single_thread import SingleThread, mock_turn, stub_api
from strategist.tests.unit.ai._single_turns import empty_strategy, held_strategy
from strategist.tests.unit.ai.tools._strategy_edit_stubs import StubAPI
from strategist_scripted.models.single_arcs import KEEP_ROW, SINGLE_BUILD_ARC

__all__ = ["mock_turn", "stub_api"]


@pytest.mark.usefixtures("mock_turn")
async def test_a_typed_message_records_the_strategy_it_found() -> None:
    message_id = uuid4()

    values = await SingleThread(held_strategy()).send(
        message_id=message_id, user_prompt="What does this hold?"
    )

    assert values["domain"].markers_for(message_id).at_arrival == CountsAtArrival(
        root_id="c", counts={"a": 900, "b": 650, "c": 410}
    )


@pytest.mark.usefixtures("mock_turn")
async def test_a_clicked_row_shows_the_count_the_result_held_before_it(
    mock_turn: ExploreDoubles, stub_api: StubAPI
) -> None:
    thread = SingleThread(empty_strategy())
    stub_api.wdk.answer_size = 900
    built = await thread.send(user_prompt=f"Every gene [[arc:{SINGLE_BUILD_ARC}]]")
    stub_api.wdk.answer_size = 410
    message_id = uuid4()

    await thread.send(
        message_id=message_id,
        user_prompt=KEEP_ROW,
        clicked_row=ClickedRow(
            row_id=built["domain"].follow_ups.rows[0].id, message_id=message_id
        ),
    )

    clicked = mock_turn.of_type("data-facts")[-1]["data"]
    assert (clicked["rootCount"], clicked["rootCountBefore"]) == (410, 900)
