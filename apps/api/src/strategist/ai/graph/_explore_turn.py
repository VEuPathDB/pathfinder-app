from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from assistant_core.conversation.vercel_adapter import DeferredToolHint
from assistant_core.graph import approvals
from assistant_core.graph.thread_history import dump_thread_history, thread_history
from assistant_core.graph.turn_state import (
    ParkedCall,
    PendingApproval,
    PendingDurableCall,
)
from assistant_core.memory.schemas import MemoryValue
from pydantic_ai.messages import ModelMessage, UserContent
from pydantic_ai.tools import DeferredToolRequests, DeferredToolResults

from strategist.ai.capabilities.metering import SpendMeter
from strategist.ai.graph._lead_durable import (
    pending_durable_call,
    record_durable_answers,
)
from strategist.ai.graph.state import PipelineState
from strategist.ai.lead.deps import LeadDeps
from strategist.domain.exchanges import Exchange, approval_card
from strategist.domain.modes import EXPLORE_PHASE


@dataclass(frozen=True)
class ExploreTurn:
    prompt: str | Sequence[UserContent] | None
    prompt_message_id: str | None
    history: list[ModelMessage] | None
    results: DeferredToolResults | None
    hints: tuple[DeferredToolHint, ...]
    answered: ParkedCall | None


def record_explore_turn(state: PipelineState) -> ExploreTurn:
    durable = state.answered_durable_call
    if durable is not None:
        return ExploreTurn(
            prompt=None,
            prompt_message_id=None,
            history=approvals.resume_history(durable),
            results=record_durable_answers(durable, state),
            hints=tuple(approvals.durable_hints(durable)),
            answered=durable,
        )
    approval = state.pending_approval
    if approval is not None:
        results = approvals.approval_results(approval, state.approval_responses)
        if (
            results is None
            or not state.approval_responses[approval.tool_call_id].approved
        ):
            state.domain.replacements_asked.pop(approval.tool_call_id, None)
        if results is not None:
            return ExploreTurn(
                prompt=None,
                prompt_message_id=None,
                history=approvals.resume_history(approval),
                results=results,
                hints=(approvals.deferred_hint(approval),),
                answered=approval,
            )
    message_id = state.user_message_id
    return ExploreTurn(
        prompt=state.user_content,
        prompt_message_id=None if message_id is None else str(message_id),
        history=thread_history(state.thread_messages_json),
        results=None,
        hints=(),
        answered=None,
    )


def explore_park(
    output: DeferredToolRequests,
    deps: LeadDeps,
    messages: list[ModelMessage],
    *,
    phase: str = EXPLORE_PHASE,
) -> PendingApproval | PendingDurableCall | None:
    durable = pending_durable_call(
        output=output, deps=deps, messages=messages, phase=phase
    )
    if durable is not None:
        return durable
    approval = approvals.pending_approval(output=output, phase=phase, messages=messages)
    if approval is None:
        return None
    return approval.model_copy(update={"user_message_id": deps.state.user_message_id})


def answer_words(state: PipelineState, card: ParkedCall) -> str:
    answers = state.user_question_answers.get(card.tool_call_id, [])
    said = [
        "; ".join([*answer.chosen_labels, *([answer.note] if answer.note else [])])
        for answer in answers
    ]
    if any(said):
        return " ".join(s for s in said if s)
    response = state.approval_responses[card.tool_call_id]
    verdict = "yes" if response.approved else "no"
    return f"{verdict}: {response.reason}" if response.reason else verdict


def explore_exchange(
    state: PipelineState,
    *,
    reply: str,
    parked: ParkedCall | None,
    answered: ParkedCall | None,
) -> Exchange:
    card = "" if parked is None else approval_card(parked.tool_name)
    if answered is None:
        return Exchange(said=state.user_prompt, reply=reply, card=card)
    if isinstance(answered, PendingDurableCall):
        return Exchange(kind="task_result", reply=reply, card=card)
    return Exchange(
        kind="card_answer",
        said=answer_words(state, answered),
        reply=reply,
        card=card,
    )


def history_delta(
    messages: list[ModelMessage] | None, *, stopped: bool, note: str | None = None
) -> dict[str, str]:
    if messages is None:
        return {}
    kept = dump_thread_history(messages, stopped=stopped, note=note)
    return {"thread_messages_json": kept}


def explore_state_delta(
    state: PipelineState,
    deps: LeadDeps,
    *,
    parked: ParkedCall | None,
    answered: ParkedCall | None,
    spent: SpendMeter,
    memories: list[MemoryValue],
) -> dict[str, Any]:
    delta: dict[str, Any] = {
        "domain": deps.state.domain,
        "retrieved_memories": memories,
        "turn_total_tokens": state.turn_total_tokens + spent.tokens,
        "turn_total_cost_usd": state.turn_total_cost_usd + spent.cost_usd,
    }
    if isinstance(parked, PendingDurableCall):
        delta["pending_durable_call"] = parked
    elif isinstance(answered, PendingDurableCall):
        delta["pending_durable_call"] = None
    if isinstance(parked, PendingApproval):
        delta["pending_approval"] = parked
    elif state.pending_approval is not None:
        delta["pending_approval"] = None
    return delta


__all__ = [
    "ExploreTurn",
    "explore_exchange",
    "explore_park",
    "explore_state_delta",
    "history_delta",
    "record_explore_turn",
]
