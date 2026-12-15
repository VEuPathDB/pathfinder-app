"""Tests for persisting DraftWorkspace across parked consult/approval pauses."""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest
from veupathdb.domain.strategy import StrategyStepNode

from strategist.ai.capabilities.metering import SpendMeter
from strategist.ai.graph import route_node
from strategist.ai.graph._explore_turn import explore_state_delta, record_explore_turn
from strategist.ai.graph.explore_node import restored_drafts
from strategist.ai.graph.route_node import route_turn_node
from strategist.ai.graph.state import PipelineState, StrategyDomainState
from strategist.domain.follow_ups import ClickedRow, FollowUpRow, FollowUpRows
from strategist.domain.modes import EXPLORE_PHASE, SINGLE_PHASE
from strategist.domain.strategy.draft import (
    DraftEntry,
    DraftStepSummary,
    DraftWorkspace,
)
from strategist.domain.strategy.draft_checkpoint import serialize_draft_workspace
from strategist.tests._support.explore_turns import update_of
from strategist.tests.unit.ai.graph import test_explore_turn
from strategist.tests.unit.ai.graph._route_turns import (
    RouteTurn,
    answer,
    approval,
    runtime,
    state,
    turn,
)

__all__ = ["turn"]


def _drafts_with_d1() -> DraftWorkspace:
    ws = DraftWorkspace()
    handle = ws.next_handle()
    ws.add(
        DraftEntry(
            summary=DraftStepSummary(
                handle=handle,
                kind="leaf",
                label="Signal peptide",
                search_name="GenesBySignalP",
                total_count=479,
            ),
            ast=StrategyStepNode(id=handle, search_name="GenesBySignalP"),
            record_keys=frozenset(),
            gene_ids=frozenset({"PF3D7_0100100"}),
            samples_by_id={},
        )
    )
    return ws


def test_explore_state_delta_persists_drafts_only_while_parked() -> None:
    held = test_explore_turn.state()
    deps = test_explore_turn.deps_of(held)
    deps.drafts = _drafts_with_d1()
    parked = test_explore_turn.parked_approval(
        phase=SINGLE_PHASE, tool_name="consult_user"
    )

    delta = explore_state_delta(
        held,
        deps,
        parked=parked,
        answered=None,
        spent=SpendMeter(),
        memories=[],
    )

    saved = delta["domain"].parked_drafts
    assert saved is not None
    assert saved.order == ["d1"]
    assert saved.counter == 1

    finished = explore_state_delta(
        held,
        deps,
        parked=None,
        answered=parked,
        spent=SpendMeter(),
        memories=[],
    )
    assert finished["domain"].parked_drafts is None


def test_restored_drafts_returns_saved_workspace_only_on_resumed_turn() -> None:
    saved = serialize_draft_workspace(_drafts_with_d1())
    resumed = test_explore_turn.state(domain=StrategyDomainState(parked_drafts=saved))

    fresh_ws = restored_drafts(resumed, fresh=True)
    resumed_ws = restored_drafts(resumed, fresh=False)

    assert fresh_ws.order == []
    assert resumed_ws.order == ["d1"]
    assert resumed_ws.next_handle() == "d2"


def test_account_switch_and_strategy_clear_drop_parked_drafts() -> None:
    saved = serialize_draft_workspace(_drafts_with_d1())
    domain = StrategyDomainState(parked_drafts=saved)
    assert domain.parked_drafts == saved

    switched = domain.for_another_account()
    domain.set_the_cleared_strategy_aside()
    after_clear = StrategyDomainState.model_validate(domain.model_dump())
    assert (switched.parked_drafts, after_clear.parked_drafts) == (None, None)


async def test_route_turn_node_keeps_drafts_on_resume_and_drops_on_new_message(
    monkeypatch: pytest.MonkeyPatch,
    turn: RouteTurn,
) -> None:
    async def _no_flag(*_args: object) -> bool:
        return False

    monkeypatch.setattr(route_node, "read_off_topic", _no_flag)

    saved = serialize_draft_workspace(_drafts_with_d1())
    card = approval(phase=SINGLE_PHASE, tool_name="consult_user")
    resuming = state(
        "build",
        "",
        pending_approval=card,
        approval_responses=answer(card),
        domain=StrategyDomainState(parked_drafts=saved),
    )

    resumed_cmd = await route_turn_node(resuming, runtime())
    assert resumed_cmd.goto == "single"
    assert "domain" not in update_of(resumed_cmd)

    abandoned_explore = PipelineState(
        conversation_id=uuid4(),
        user_id=uuid4(),
        site_id="plasmodb",
        mode="build",
        user_prompt="Never mind, start fresh.",
        pending_approval=approval(phase=EXPLORE_PHASE, tool_name="consult_user"),
        approval_responses={},
        domain=StrategyDomainState(parked_drafts=saved),
    )
    abandoned_cmd = await route_turn_node(abandoned_explore, runtime())
    assert update_of(abandoned_cmd)["domain"].parked_drafts is None

    # Abandoning a SINGLE_PHASE card via typed message starts a fresh explore turn
    # with an empty DraftWorkspace rather than restoring the discarded card's drafts.
    abandoned_single = PipelineState(
        conversation_id=uuid4(),
        user_id=uuid4(),
        site_id="plasmodb",
        mode="build",
        user_prompt="Never mind, start fresh.",
        pending_approval=card,
        approval_responses={},
        domain=StrategyDomainState(parked_drafts=saved),
    )
    turn_view = record_explore_turn(abandoned_single)
    assert turn_view.answered is None
    assert restored_drafts(abandoned_single, fresh=True).order == []
    assert turn.chunks() == []


async def test_clicked_row_clears_parked_drafts(turn: RouteTurn) -> None:
    msg = UUID(int=7)
    row = FollowUpRow(id="r1", label="Which stage?", kind="ask")
    saved = serialize_draft_workspace(_drafts_with_d1())
    clicked = state(
        "build",
        row.label,
        user_message_id=msg,
        clicked_row=ClickedRow(row_id=row.id, message_id=msg),
        domain=StrategyDomainState(
            follow_ups=FollowUpRows().replaced_by([row]),
            parked_drafts=saved,
        ),
    )

    cmd = await route_turn_node(clicked, runtime())
    assert update_of(cmd)["domain"].parked_drafts is None
    assert turn.chunks() == []
