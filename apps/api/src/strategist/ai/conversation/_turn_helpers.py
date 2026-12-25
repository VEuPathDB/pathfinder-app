from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from assistant_core.conversation.event_writer import ChatWriter
from assistant_core.graph.turn_state import DurableTaskResult, UserQuestionAnswer
from assistant_core.platform.observability import current_trace_id
from assistant_core.spec import TurnStart
from langchain_core.runnables import RunnableConfig
from pydantic import BaseModel, ValidationError
from pydantic_ai.ui.vercel_ai._utils import iter_tool_approval_responses
from pydantic_ai.ui.vercel_ai.request_types import (
    DataUIPart,
    ToolApprovalResponded,
)

from strategist.ai.conversation.request_body import (
    USER_QUESTION_ANSWERS_TYPE,
    ChatRequestBody,
    UserQuestionAnswersPayload,
)
from strategist.domain.follow_ups import ClickedRow, FocusedStep

# A turn that writes one of these waits for a later turn to continue its message.
SUSPENDING_CHUNK_TYPES = frozenset(
    {"data-background-task-started", "tool-approval-request"}
)
TURN_WITHDRAWN_CHUNK_TYPE = "data-turn-withdrawn"


def thread_config(body: ChatRequestBody, turn_message_id: UUID) -> RunnableConfig:
    return {
        "configurable": {"thread_id": str(body.conversation_id)},
        "metadata": {
            "turn_id": str(turn_message_id),
            "user_prompt_preview": body.last_user_text[:120],
        },
    }


def resolve_site_id(
    *,
    chat_site_id: str | None,
    body_site_id: str,
    conversation_id: UUID,
) -> str:
    if chat_site_id is not None and chat_site_id.strip() != "":
        return chat_site_id
    if body_site_id.strip() != "":
        return body_site_id
    msg = (
        f"site_id could not be resolved for chat {conversation_id}: "
        f"conversation.site_id={chat_site_id!r}, body.site_id={body_site_id!r}"
    )
    raise ValueError(msg)


def extract_approval_responses(
    incoming: ChatRequestBody,
) -> dict[str, ToolApprovalResponded]:
    return dict(iter_tool_approval_responses(incoming.messages))


def _extract_user_question_answers(
    incoming: ChatRequestBody,
) -> dict[str, list[UserQuestionAnswer]]:
    """Pull ``data-user-question-answers`` parts out of assistant messages.

    Returns ``{tool_call_id: [UserQuestionAnswer, ...]}`` so the
    ``consult_user`` body can hand the Lead the user's answers.
    """
    out: dict[str, list[UserQuestionAnswer]] = {}
    for msg in incoming.messages:
        if msg.role != "assistant":
            continue
        for part in msg.parts:
            if not isinstance(part, DataUIPart):
                continue
            if part.type != USER_QUESTION_ANSWERS_TYPE:
                continue
            payload = UserQuestionAnswersPayload.model_validate(part.data)
            out[payload.tool_call_id] = payload.answers
    return out


def build_turn_start(
    incoming: ChatRequestBody,
    user_id: UUID,
    *,
    turn_message_id: UUID,
    turn_start_event_id: int,
    durable_result: DurableTaskResult | None = None,
    durable_results: tuple[DurableTaskResult, ...] = (),
) -> TurnStart:
    """The turn's inputs, for the assistant's state factory to shape."""
    resume = incoming.is_approval_resume or durable_result is not None
    return TurnStart(
        durable_result=durable_result,
        durable_results=durable_results,
        conversation_id=incoming.conversation_id,
        user_id=user_id,
        site_id=incoming.site_id,
        mode=incoming.mode,
        turn_message_id=turn_message_id,
        turn_start_event_id=turn_start_event_id,
        turn_trace_id=current_trace_id(),
        turn_created_at=datetime.now(UTC).isoformat(),
        is_resume=resume,
        user_message_id=None if resume else incoming.last_user_message_id,
        user_prompt="" if resume else incoming.last_user_text,
        user_files=() if resume else tuple(incoming.last_user_files),
        approval_responses=extract_approval_responses(incoming),
        user_question_answers=_extract_user_question_answers(incoming),
    )


def clicked_row_input(
    incoming: ChatRequestBody, start: TurnStart
) -> dict[str, ClickedRow]:
    if incoming.row_id is None or start.user_message_id is None:
        return {}
    return {
        "clicked_row": ClickedRow(
            row_id=incoming.row_id, message_id=start.user_message_id
        )
    }


def focused_step_input(
    incoming: ChatRequestBody, start: TurnStart
) -> dict[str, FocusedStep]:
    step_ids = incoming.effective_focus_step_ids
    if not step_ids or start.user_message_id is None:
        return {}
    return {
        "focused_step": FocusedStep(
            step_id=step_ids[0],
            step_ids=step_ids,
            message_id=start.user_message_id,
        )
    }


def turn_options_input(incoming: ChatRequestBody) -> dict[str, object]:
    """Per-turn execution options sent from client Settings on each submit."""
    return {
        "code_execution_enabled": incoming.code_execution_enabled,
        "plan_execute": incoming.plan_execute,
        "plan_execute_provider": incoming.plan_execute_provider,
    }


class _ChunkEnvelope(BaseModel):
    chunk: dict[str, Any]


def _extract_chunk(payload: object) -> dict[str, Any] | None:
    """Pull a v6 chunk dict out of the ``{"chunk": {...}}`` writer envelope."""
    if not isinstance(payload, dict):
        return None
    try:
        envelope = _ChunkEnvelope.model_validate(payload)
    except ValidationError:
        return None
    return envelope.chunk


@dataclass
class DriveResult:
    suspended: bool = False
    encountered_error: bool = False
    cancelled: bool = False
    withdrawn: bool = False


@dataclass
class StreamConsumerCtx:
    compiled_graph: Any
    graph_input: dict[str, Any]
    thread_config: RunnableConfig
    runtime_context: Any
    writer: ChatWriter
    result: DriveResult


async def consume_graph_stream(ctx: StreamConsumerCtx) -> None:
    async for payload in ctx.compiled_graph.astream(
        ctx.graph_input,
        config=ctx.thread_config,
        context=ctx.runtime_context,
        stream_mode="custom",
    ):
        await handle_custom_chunk(payload, ctx.result, ctx.writer)


async def handle_custom_chunk(
    payload: object,
    result: DriveResult,
    writer: ChatWriter,
) -> None:
    chunk = _extract_chunk(payload)
    if chunk is None:
        return
    if chunk.get("type") in SUSPENDING_CHUNK_TYPES:
        result.suspended = True
    if chunk.get("type") == TURN_WITHDRAWN_CHUNK_TYPE:
        result.withdrawn = True
    await writer.write(chunk)
