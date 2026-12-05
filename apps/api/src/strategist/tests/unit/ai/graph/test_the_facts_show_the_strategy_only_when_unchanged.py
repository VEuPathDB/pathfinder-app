from __future__ import annotations

import pytest

from strategist.tests._support.explore_turns import ExploreDoubles
from strategist.tests.unit.ai._single_thread import SingleThread, mock_turn, stub_api
from strategist.tests.unit.ai._single_turns import empty_strategy, held_strategy
from strategist_scripted.models.single_arcs import SINGLE_BUILD_ARC

__all__ = ["mock_turn", "stub_api"]


@pytest.mark.usefixtures("stub_api")
async def test_a_turn_that_changed_the_strategy_never_shows_its_strategy(
    mock_turn: ExploreDoubles,
) -> None:
    await SingleThread(empty_strategy()).send(
        user_prompt=f"Every gene [[arc:{SINGLE_BUILD_ARC}]]"
    )

    written = [part["data"] for part in mock_turn.of_type("data-facts")]
    assert [facts["showsStrategy"] for facts in written] == [False] * len(written)
    assert (len(written) > 0, written[-1]["rootCount"] is not None) == (True, True)


@pytest.mark.usefixtures("stub_api")
async def test_a_read_turn_shows_its_strategy_once_the_turn_settles(
    mock_turn: ExploreDoubles,
) -> None:
    await SingleThread(held_strategy()).send(user_prompt="What does this hold?")

    shown = [part["data"]["showsStrategy"] for part in mock_turn.of_type("data-facts")]
    assert shown == [*([False] * (len(shown) - 1)), True]
