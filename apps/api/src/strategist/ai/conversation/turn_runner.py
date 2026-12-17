from __future__ import annotations

import asyncio
import contextlib
import dataclasses
from collections.abc import Mapping
from dataclasses import dataclass, field
from functools import partial
from typing import Any
from uuid import UUID

from assistant_core.conversation.event_writer import ChatWriter
from assistant_core.conversation.open_parts import OpenParts, close_open_parts
from assistant_core.graph.approvals import approval_answer_events
from assistant_core.graph.stream_events import (
    turn_failed_event,
    turn_status_event,
    turn_stopped_event,
)
from assistant_core.graph.thread_history import keep_the_stopped_history
from assistant_core.graph.turn_state import DurableTaskResult
from assistant_core.platform.context import PhaseOverrides, attach_phase_overrides
from assistant_core.platform.db import async_session_factory
from assistant_core.platform.logging import get_logger
from assistant_core.platform.observability import TraceScope, traced
from assistant_core.spec import (
    AssistantSpec,
    TurnContextRequest,
    TurnStart,
    turn_input,
)
from langchain_core.runnables import RunnableConfig
from pydantic_ai.ui.vercel_ai.response_types import (
    DoneChunk,
    ErrorChunk,
    FinishChunk,
    StartChunk,
)
from veupathdb_mcp.search_line import told_while_waiting

from strategist.ai.capabilities.metering import spend_charged_to
from strategist.ai.capabilities.screened_sources import screened_sources
from strategist.ai.conversation._turn_helpers import (
    _extract_chunk,
    build_turn_start,
    clicked_row_input,
    focused_step_input,
    resolve_site_id,
    turn_options_input,
)
from strategist.ai.conversation.line_waits import LineWaits
from strategist.ai.conversation.request_body import ChatRequestBody
from strategist.ai.conversation.title_generator import charged_conversation_title
from strategist.ai.conversation.tracking_writer import TrackingWriter
from strategist.ai.conversation.turn_failure import (
    TurnEnding,
    turn_closed_on_failure,
    turn_failure_text,
)
from strategist.ai.conversation.turn_stop import watch_for_cancel
from strategist.ai.conversation.turn_title import write_turn_name
from strategist.domain.turn_writes import TurnWrites
from strategist.platform.log_ids import LogIds, log_ids_scope
from strategist.services.conversations.turns import load_conversation, writes_named_by
from strategist.services.search_waits import researcher_search_turn

logger = get_logger(__name__)


# A turn that writes one of these waits for a later turn to continue its message.
_SUSPENDING = frozenset({"data-background-task-started", "tool-approval-request"})
_TURN_WITHDRAWN = "data-turn-withdrawn"


@dataclass
class _DriveResult:
    suspended: bool = False
    encountered_error: bool = False
    cancelled: bool = False
    withdrawn: bool = False


@dataclass
class _StreamConsumerCtx:
    compiled_graph: Any
    graph_input: dict[str, Any]
    thread_config: RunnableConfig
    runtime_context: Any
    writer: ChatWriter
    result: _DriveResult


@dataclass(frozen=True)
class TurnRequest:
    """One turn's inputs: who asked, and what answer it carries.

    ``durable_result`` marks the turn a worker opens to answer a durable call
    the thread parked; ``durable_results`` answers every call the same model
    step parked.
    """

    body: ChatRequestBody
    user_id: UUID
    durable_result: DurableTaskResult | None = None
    durable_results: tuple[DurableTaskResult, ...] = ()
    trace_labels: Mapping[str, str] = field(default_factory=dict)


def turn_trace_scope(
    request: TurnRequest, assistant_id: str, turn_id: UUID
) -> TraceScope:
    """The root span one turn runs under, on its thread's session."""
    body = request.body
    resumed = request.durable_result is not None
    return TraceScope(
        name=assistant_id,
        session_id=body.conversation_id,
        user_id=request.user_id,
        tags=(body.site_id,),
        metadata={
            "assistant_id": assistant_id,
            "turn_id": str(turn_id),
            "site_id": body.site_id,
            "turn_kind": "durable_completion" if resumed else "message",
            **request.trace_labels,
        },
        input_text="" if resumed else body.last_user_text,
    )


async def run_turn(
    *,
    request: TurnRequest,
    spec: AssistantSpec,
    compiled_graph: Any,
    memory_store: Any,
    writer: ChatWriter,
) -> None:
    """Drive one chat turn to completion, writing chunks through ``writer``.

    Runs to completion regardless of client state; a disconnect cancels nothing.
    The procrastinate worker that calls this coroutine is the owner; any client
    reattaches via the events SSE endpoint in a later task.
    """
    body = request.body
    async with (
        turn_closed_on_failure(writer) as ending,
        contextlib.AsyncExitStack() as tool_source_sessions,
    ):
        tool_source_sessions.enter_context(researcher_search_turn(ending))
        await tool_source_sessions.enter_async_context(
            spend_charged_to(async_session_factory, user_id=request.user_id)
        )
        conversation = await load_conversation(body.conversation_id)
        effective_site_id = resolve_site_id(
            chat_site_id=conversation.site_id if conversation is not None else None,
            body_site_id=body.site_id,
            conversation_id=body.conversation_id,
        )
        body = body.model_copy(update={"site_id": effective_site_id})
        resolved = await tool_source_sessions.enter_async_context(
            screened_sources(spec.tool_sources),
        )
        runtime_context = await spec.build_turn_context(
            TurnContextRequest(
                conversation=conversation,
                site_id=effective_site_id,
                user_id=request.user_id,
                memory_store=memory_store,
                cancel_event=asyncio.Event(),
                phase_models=body.runtime_phase_models,
                phase_reasoning=body.runtime_phase_reasoning,
                tool_sources=dict(resolved.by_name),
            ),
        )
        request = dataclasses.replace(request, body=body)
        # Work this turn defers outlives the turn, so it reads the picks here.
        with (
            log_ids_scope(LogIds(site_id=effective_site_id)),
            traced(turn_trace_scope(request, spec.assistant_id, ending.turn_id)),
            attach_phase_overrides(
                PhaseOverrides(
                    models=body.runtime_phase_models,
                    reasoning=body.runtime_phase_reasoning,
                ),
            ),
        ):
            await _run_turn_with_context(
                request=request,
                spec=spec,
                compiled_graph=compiled_graph,
                runtime_context=runtime_context,
                writer=ending,
                named=conversation is not None and bool(conversation.name),
            )


async def _run_turn_with_context(
    *,
    request: TurnRequest,
    spec: AssistantSpec,
    compiled_graph: Any,
    runtime_context: Any,
    writer: TurnEnding,
    named: bool,
) -> None:
    body = request.body
    turn_message_id = writer.turn_id
    turn_token = await spec.turn_prologue(body.conversation_id)
    start_event_id = await writer.write(
        StartChunk(message_id=str(turn_message_id)).model_dump(
            by_alias=True,
            mode="json",
            exclude_none=True,
        ),
    )
    await writer.write(
        turn_status_event(label="Starting the turn").model_dump(
            by_alias=True,
            mode="json",
            exclude_none=True,
        ),
    )
    turn_start = _turn_start(request, writer, start_event_id)
    for answer in approval_answer_events(turn_start.approval_responses):
        await writer.write(
            answer.model_dump(by_alias=True, mode="json", exclude_none=True),
        )
    graph_input = {
        **turn_input(spec.build_initial_state(turn_start)),
        **clicked_row_input(body, turn_start),
        **focused_step_input(body, turn_start),
        **turn_options_input(body),
    }

    title_task: asyncio.Task[str] | None = None
    if body.last_user_text.strip() and not named:
        title_task = asyncio.create_task(
            charged_conversation_title(
                body.last_user_text, spec.build_mock_model, user_id=request.user_id
            ),
        )

    writer.graph_ran = True
    turn = TurnWrites(conversation_id=body.conversation_id, message_id=turn_message_id)
    with writes_named_by(turn):
        result = await _drive_graph(
            body=body,
            graph_input=graph_input,
            compiled_graph=compiled_graph,
            runtime_context=runtime_context,
            writer=writer,
        )

    title_task = title_of_a_kept_prompt(title_task, result)
    finish_reason = (
        "error"
        if result.encountered_error
        else "other"
        if result.suspended or result.cancelled
        else "stop"
    )
    if result.cancelled:
        note = await spec.turn_cancel(body.conversation_id, turn_token)
        await keep_the_stopped_history(
            compiled_graph, _thread_config(body, turn_message_id), note
        )
        await writer.write(
            turn_stopped_event().model_dump(
                by_alias=True,
                mode="json",
                exclude_none=True,
            ),
        )
    if spec.turn_epilogue is not None:
        with writes_named_by(turn):
            epilogue = await spec.turn_epilogue(
                body.conversation_id, message_id=turn_message_id
            )
        for chunk in epilogue:
            await writer.write(chunk)
    await write_turn_name(
        title_task,
        body.conversation_id,
        writer,
        title_for=partial(
            charged_conversation_title,
            mock_model=spec.build_mock_model,
            user_id=request.user_id,
        ),
    )
    await writer.write(
        FinishChunk(finish_reason=finish_reason).model_dump(
            by_alias=True,
            mode="json",
            exclude_none=True,
        ),
    )
    await writer.write(
        DoneChunk().model_dump(by_alias=True, mode="json", exclude_none=True),
    )


def title_of_a_kept_prompt(
    title_task: asyncio.Task[str] | None, result: _DriveResult
) -> asyncio.Task[str] | None:
    if title_task is None or not result.withdrawn:
        return title_task
    title_task.cancel()
    return None


async def _consume_graph_stream(ctx: _StreamConsumerCtx) -> None:
    async for payload in ctx.compiled_graph.astream(
        ctx.graph_input,
        config=ctx.thread_config,
        context=ctx.runtime_context,
        stream_mode="custom",
    ):
        await _handle_custom(payload, ctx.result, ctx.writer)


def _turn_start(
    request: TurnRequest,
    writer: ChatWriter,
    start_event_id: int,
) -> TurnStart:
    return build_turn_start(
        request.body,
        request.user_id,
        turn_message_id=writer.turn_id,
        turn_start_event_id=start_event_id - 1,
        durable_result=request.durable_result,
        durable_results=request.durable_results,
    )


def _thread_config(body: ChatRequestBody, turn_message_id: UUID) -> RunnableConfig:
    return {
        "configurable": {"thread_id": str(body.conversation_id)},
        "metadata": {
            "turn_id": str(turn_message_id),
            "user_prompt_preview": body.last_user_text[:120],
        },
    }


async def _drive_graph(
    *,
    body: ChatRequestBody,
    graph_input: dict[str, Any],
    compiled_graph: Any,
    runtime_context: Any,
    writer: ChatWriter,
) -> _DriveResult:
    result = _DriveResult()
    open_parts = OpenParts()
    tracked = TrackingWriter(
        inner=writer,
        conversation_id=writer.conversation_id,
        turn_id=writer.turn_id,
        open_parts=open_parts,
    )
    turn_message_id: UUID = graph_input["turn_message_id"]
    thread_config = _thread_config(body, turn_message_id)
    cancel_event: asyncio.Event = runtime_context.cancel_event

    with told_while_waiting(LineWaits(writer=tracked)):
        consume_task = asyncio.create_task(
            _consume_graph_stream(
                _StreamConsumerCtx(
                    compiled_graph=compiled_graph,
                    graph_input=graph_input,
                    thread_config=thread_config,
                    runtime_context=runtime_context,
                    writer=tracked,
                    result=result,
                ),
            ),
        )

    async def _kill_on_cancel() -> None:
        await cancel_event.wait()
        consume_task.cancel()

    cancel_watcher = asyncio.create_task(
        watch_for_cancel(
            conversation_id=body.conversation_id,
            turn_id=turn_message_id,
            cancel_event=cancel_event,
        ),
    )
    killer = asyncio.create_task(_kill_on_cancel())
    try:
        await consume_task
    except asyncio.CancelledError:
        if cancel_event.is_set():
            result.cancelled = True
            await close_open_parts(tracked, open_parts, "Stopped by the user.")
        else:
            raise
    except Exception as exc:
        result.encountered_error = True
        logger.exception(
            "Turn runner failed",
            error_type=type(exc).__name__,
        )
        error_text = turn_failure_text(exc, graph_ran=True)
        await close_open_parts(tracked, open_parts, error_text)
        for chunk in (
            ErrorChunk(error_text=error_text),
            turn_failed_event(error_text=error_text),
        ):
            await tracked.write(
                chunk.model_dump(by_alias=True, mode="json", exclude_none=True),
            )
    finally:
        cancel_watcher.cancel()
        killer.cancel()
        for task in (cancel_watcher, killer):
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task
    return result


async def _handle_custom(
    payload: object,
    result: _DriveResult,
    writer: ChatWriter,
) -> None:
    chunk = _extract_chunk(payload)
    if chunk is None:
        return
    if chunk.get("type") in _SUSPENDING:
        result.suspended = True
    if chunk.get("type") == _TURN_WITHDRAWN:
        result.withdrawn = True
    await writer.write(chunk)
