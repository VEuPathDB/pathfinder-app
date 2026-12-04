from __future__ import annotations

from uuid import uuid4

from assistant_core.graph.turn_state import PendingApproval
from pydantic_ai.messages import (
    ModelMessage,
    ModelMessagesTypeAdapter,
    ModelRequest,
    UserPromptPart,
)
from pydantic_ai.ui.vercel_ai.request_types import ToolApprovalResponded

from strategist.ai.graph._explore_turn import record_explore_turn
from strategist.ai.graph.state import PipelineState, StrategyDomainState
from strategist.domain.modes import SINGLE_PHASE

_CALL = "call-card"


def parked_approval() -> PendingApproval:
    prior: list[ModelMessage] = [
        ModelRequest(parts=[UserPromptPart(content="Build kinases")])
    ]
    return PendingApproval(
        phase=SINGLE_PHASE,
        tool_call_id=_CALL,
        tool_name="build_strategy",
        tool_args={"root": {"searchName": "GenesByTaxon"}},
        prior_messages_json=ModelMessagesTypeAdapter.dump_json(prior).decode(),
    )


def state(**fields: object) -> PipelineState:
    return PipelineState.model_validate(
        {
            "conversation_id": uuid4(),
            "user_id": uuid4(),
            "site_id": "plasmodb",
            "mode": "build",
            "user_message_id": uuid4(),
            **fields,
        }
    )


def responded(approved: bool) -> ToolApprovalResponded:
    return ToolApprovalResponded(id="approval-1", approved=approved)


def test_a_no_to_a_replacement_forgets_the_revision_it_asked_about() -> None:
    parked = parked_approval()
    held = state(
        pending_approval=parked,
        approval_responses={parked.tool_call_id: responded(False)},
        domain=StrategyDomainState(
            replacements_asked={parked.tool_call_id: "rev-1", "other-call": "rev-2"}
        ),
    )

    record_explore_turn(held)

    assert held.domain.replacements_asked == {"other-call": "rev-2"}


def test_a_typed_message_over_a_replacement_forgets_the_revision() -> None:
    parked = parked_approval()
    held = state(
        user_prompt="Start from kinases instead",
        pending_approval=parked,
        domain=StrategyDomainState(
            replacements_asked={parked.tool_call_id: "rev-1", "other-call": "rev-2"}
        ),
    )

    turn = record_explore_turn(held)

    assert (turn.answered, held.domain.replacements_asked) == (
        None,
        {"other-call": "rev-2"},
    )


def test_a_yes_to_a_replacement_keeps_the_revision_for_the_tool_to_compare() -> None:
    parked = parked_approval()
    held = state(
        pending_approval=parked,
        approval_responses={parked.tool_call_id: responded(True)},
        domain=StrategyDomainState(replacements_asked={parked.tool_call_id: "rev-1"}),
    )

    record_explore_turn(held)

    assert held.domain.replacements_asked == {parked.tool_call_id: "rev-1"}
