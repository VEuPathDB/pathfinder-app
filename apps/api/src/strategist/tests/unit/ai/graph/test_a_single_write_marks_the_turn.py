from __future__ import annotations

from uuid import uuid4

import pytest
from pydantic_ai.ui.vercel_ai.request_types import ToolApprovalResponded
from pydantic_ai.usage import UsageLimits

from strategist.ai.graph import explore_node
from strategist.ai.single import rows
from strategist.domain.gene_preview import GENE_PREVIEW_PART
from strategist.domain.turn_facts import UnsavedSetFact
from strategist.platform.config import get_settings
from strategist.tests._support.explore_turns import ExploreDoubles
from strategist.tests.unit.ai._single_thread import (
    SingleThread,
    mock_turn,
    replies,
    stub_api,
    transcript,
)
from strategist.tests.unit.ai._single_turns import (
    asked,
    empty_strategy,
    held_strategy,
)
from strategist.tests.unit.ai.tools._strategy_edit_stubs import StubAPI
from strategist_scripted.models.single_arcs import (
    SINGLE_BUILD_ARC,
    SINGLE_REPLACE_ARC,
)

__all__ = ["asked", "mock_turn", "stub_api"]

_LANDED = (
    "The change shown beside this reply landed and was not checked. Ask me "
    "to check it and I will go on from there."
)


@pytest.mark.usefixtures("mock_turn", "stub_api")
async def test_a_single_build_marks_the_turn_as_changed() -> None:
    message_id = uuid4()

    values = await SingleThread(empty_strategy()).send(
        message_id=message_id, user_prompt=f"Every gene [[arc:{SINGLE_BUILD_ARC}]]"
    )

    markers = values["domain"].markers_for(message_id)
    assert (markers.edited, markers.strategy_writes, markers.changed_strategy) == (
        True,
        1,
        True,
    )


@pytest.mark.usefixtures("stub_api")
async def test_a_single_build_stopped_by_its_budget_reports_the_change(
    mock_turn: ExploreDoubles, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        explore_node, "lead_usage_limits", lambda: UsageLimits(request_limit=1)
    )

    session = empty_strategy()

    await SingleThread(session).send(
        user_prompt=f"Every gene [[arc:{SINGLE_BUILD_ARC}]]"
    )

    graph = session.graph
    assert graph is not None
    [step] = graph.steps.values()
    said = replies(mock_turn)
    assert (
        f'This turn added 1 search step: "{step.display_label}".' in said,
        "added no search step" in said,
        "This turn changed nothing." in said,
        "The strategy above is built but not yet checked against" in said,
    ) == (True, False, False, True)


@pytest.mark.usefixtures("stub_api")
async def test_a_single_build_stopped_on_an_error_says_the_change_landed(
    mock_turn: ExploreDoubles, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def _fails(*_args: object) -> list[int | None]:
        msg = "the row counts failed"
        raise RuntimeError(msg)

    monkeypatch.setattr(rows, "measured_counts", _fails)

    await SingleThread(empty_strategy()).send(
        user_prompt=f"Every gene [[arc:{SINGLE_BUILD_ARC}]]"
    )

    said = replies(mock_turn)
    assert (_LANDED in said, "start over from it" in said) == (True, False)


@pytest.mark.usefixtures("mock_turn")
async def test_a_single_build_over_the_cap_says_the_result_was_not_saved(
    mock_turn: ExploreDoubles, stub_api: StubAPI
) -> None:
    cap = get_settings().step_genes_cap
    stub_api.wdk.answer_size = cap + 1

    await SingleThread(empty_strategy()).send(
        user_prompt=f"Every gene [[arc:{SINGLE_BUILD_ARC}]]"
    )

    facts = mock_turn.of_type("data-facts")[-1]["data"]
    assert UnsavedSetFact.model_validate(facts["unsaved"]) == UnsavedSetFact(
        count=cap + 1, cap=cap, record_noun="gene"
    )


@pytest.mark.parametrize(("approved", "previews"), [(True, 1), (False, 0)])
async def test_a_parked_replace_previews_only_the_run_that_writes(
    mock_turn: ExploreDoubles,
    stub_api: StubAPI,
    *,
    approved: bool,
    previews: int,
) -> None:
    stub_api.wdk.records = [transcript(i) for i in range(3)]
    thread = SingleThread(held_strategy())
    message_id = uuid4()

    parked = await thread.send(
        message_id=message_id,
        user_prompt=f"Start over [[arc:{SINGLE_REPLACE_ARC}]]",
    )
    shown_while_parked = len(mock_turn.of_type(GENE_PREVIEW_PART))
    card = parked["pending_approval"]
    await thread.send(
        message_id=message_id,
        approval_responses={
            card.tool_call_id: ToolApprovalResponded(id="a-1", approved=approved)
        },
    )

    assert (shown_while_parked, len(mock_turn.of_type(GENE_PREVIEW_PART))) == (
        0,
        previews,
    )
