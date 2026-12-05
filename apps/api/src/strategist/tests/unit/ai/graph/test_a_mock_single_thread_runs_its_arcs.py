from __future__ import annotations

from uuid import uuid4

import pytest
from pydantic_ai.ui.vercel_ai.request_types import ToolApprovalResponded
from veupathdb.wdk import WDKStepTree

from strategist.domain.follow_ups import ClickedRow
from strategist.domain.modes import SINGLE_PHASE
from strategist.domain.result_line import RESULT_LINE_PART
from strategist.services.strategies.sync_state import ensure_sync_state
from strategist.tests._support.explore_turns import ExploreDoubles
from strategist.tests.unit.ai._single_thread import (
    SingleThread,
    mock_turn,
    replies,
    stub_api,
)
from strategist.tests.unit.ai._single_turns import (
    REPLACE_QUESTION,
    Asked,
    asked,
    empty_strategy,
    held_strategy,
)
from strategist.tests.unit.ai.tools._strategy_edit_stubs import StubAPI
from strategist_scripted.models.played import FOLLOW_UP_QUESTION
from strategist_scripted.models.single_arcs import (
    BUILT_REPLY,
    KEEP_ROW,
    REPLACED_REPLY,
    ROW_REPLY,
    ROWS,
    SINGLE_BUILD_ARC,
    SINGLE_ECHO,
    SINGLE_REPLACE_ARC,
    SINGLE_ROW_ARC,
)

__all__ = ["asked", "mock_turn", "stub_api"]


@pytest.mark.usefixtures("mock_turn")
async def test_a_mock_build_turn_builds_and_offers_its_rows(
    mock_turn: ExploreDoubles, stub_api: StubAPI
) -> None:
    thread = SingleThread(empty_strategy())

    values = await thread.send(
        user_prompt=f"Protein-coding genes [[arc:{SINGLE_BUILD_ARC}]]"
    )

    rows = values["domain"].follow_ups.rows
    assert (stub_api.created_searches(), [r.label for r in rows]) == (
        ["GenesByTaxon"],
        [*ROWS, FOLLOW_UP_QUESTION],
    )
    assert BUILT_REPLY in replies(mock_turn)


@pytest.mark.usefixtures("mock_turn")
async def test_a_turn_that_builds_shows_one_result_line(
    mock_turn: ExploreDoubles, stub_api: StubAPI
) -> None:
    stub_api.wdk.answer_size = 479
    session = empty_strategy()
    thread = SingleThread(session)

    await thread.send(user_prompt=f"Every gene [[arc:{SINGLE_BUILD_ARC}]]")

    sync = session.sync_state
    assert sync is not None
    [line] = mock_turn.of_type(RESULT_LINE_PART)
    assert line["data"] == {
        "size": "479 genes",
        "siteName": "PlasmoDB",
        "downloadUrl": (
            f"/strategist/api/v1/exports/conversations/{thread.conversation_id}"
            f"/result?format=csv&step={sync.wdk_root_step_id}"
        ),
        "url": (
            "https://qa.plasmodb.org/plasmo.qa/app/workspace/strategies/"
            f"{sync.wdk_strategy_id}/{sync.wdk_root_step_id}/summary:_default"
        ),
    }
    assert stub_api.wdk.sent["POST /users/N/steps/N/reports/standard"] == 0


@pytest.mark.usefixtures("mock_turn")
async def test_a_turn_that_changes_nothing_shows_no_result_line(
    mock_turn: ExploreDoubles, stub_api: StubAPI
) -> None:
    session = held_strategy()
    ensure_sync_state(session).wdk_step_tree = WDKStepTree(step_id=300)

    await SingleThread(session).send(user_prompt=f"Go on [[arc:{SINGLE_ROW_ARC}]]")

    assert mock_turn.of_type(RESULT_LINE_PART) == []


@pytest.mark.usefixtures("mock_turn")
async def test_a_mock_row_turn_offers_new_rows(mock_turn: ExploreDoubles) -> None:
    thread = SingleThread(held_strategy())

    values = await thread.send(user_prompt=f"Keep going [[arc:{SINGLE_ROW_ARC}]]")

    assert [r.label for r in values["domain"].follow_ups.rows] == [
        *ROWS,
        FOLLOW_UP_QUESTION,
    ]
    assert ROW_REPLY in replies(mock_turn)


@pytest.mark.usefixtures("mock_turn")
async def test_a_mock_build_over_a_strategy_asks_and_replaces_on_a_yes(
    mock_turn: ExploreDoubles, stub_api: StubAPI, asked: Asked
) -> None:
    session = held_strategy()
    thread = SingleThread(session)

    parked = await thread.send(user_prompt=f"Start over [[arc:{SINGLE_REPLACE_ARC}]]")
    card = parked["pending_approval"]
    await thread.send(
        approval_responses={
            card.tool_call_id: ToolApprovalResponded(id="a-1", approved=True)
        }
    )

    graph = session.graph
    assert graph is not None
    assert (card.phase, asked.summaries(), stub_api.created_searches()) == (
        SINGLE_PHASE,
        [REPLACE_QUESTION],
        ["GenesByTaxon"],
    )
    assert {"a", "b", "c"} & set(graph.steps) == set()
    assert REPLACED_REPLY in replies(mock_turn)


@pytest.mark.usefixtures("mock_turn")
async def test_a_clicked_row_is_applied_before_the_mock_agent_answers(
    mock_turn: ExploreDoubles, stub_api: StubAPI
) -> None:
    session = empty_strategy()
    thread = SingleThread(session)
    built = await thread.send(user_prompt=f"Every gene [[arc:{SINGLE_BUILD_ARC}]]")
    row = built["domain"].follow_ups.rows[0]
    message_id = uuid4()

    clicked = await thread.send(
        message_id=message_id,
        user_prompt=KEEP_ROW,
        clicked_row=ClickedRow(row_id=row.id, message_id=message_id),
    )

    outcome = clicked["domain"].markers_for(message_id).row_outcome
    graph = session.graph
    assert graph is not None
    assert (row.label, outcome.applied, outcome.row.id) == (KEEP_ROW, True, row.id)
    assert (stub_api.created_searches(), len(graph.steps)) == (
        ["GenesByTaxon", "GenesByTaxon"],
        3,
    )
    assert SINGLE_ECHO in replies(mock_turn)


@pytest.mark.usefixtures("mock_turn")
async def test_a_clicked_row_shows_the_result_it_made(
    mock_turn: ExploreDoubles, stub_api: StubAPI
) -> None:
    thread = SingleThread(empty_strategy())
    built = await thread.send(user_prompt=f"Every gene [[arc:{SINGLE_BUILD_ARC}]]")
    message_id = uuid4()

    await thread.send(
        message_id=message_id,
        user_prompt=KEEP_ROW,
        clicked_row=ClickedRow(
            row_id=built["domain"].follow_ups.rows[0].id, message_id=message_id
        ),
    )

    [_, clicked] = mock_turn.of_type(RESULT_LINE_PART)
    assert clicked["data"]["size"] == "100 genes"
