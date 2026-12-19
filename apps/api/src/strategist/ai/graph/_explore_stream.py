"""Shared agent streaming loop, code-execution translation, and reply settlement."""

from __future__ import annotations

from collections.abc import AsyncGenerator, Callable, Sequence
from dataclasses import dataclass
from functools import partial
from typing import Any
from uuid import uuid4

from assistant_core.capabilities.repetition_guard import RepetitionGuard
from assistant_core.capabilities.tool_input_guard import (
    ToolInputBreach,
    ToolInputStreamGuard,
)
from assistant_core.conversation.history import context_compaction
from assistant_core.conversation.vercel_adapter import PhaseStreamEmitter
from assistant_core.graph.emit import emit_chunk
from assistant_core.graph.thread_history import ForeignCallsAsText
from pydantic_ai import AgentRunResultEvent, CodeExecutionTool
from pydantic_ai.capabilities import NativeTool
from pydantic_ai.exceptions import UnexpectedModelBehavior, UsageLimitExceeded
from pydantic_ai.messages import AgentStreamEvent
from pydantic_ai.tools import DeferredToolRequests
from pydantic_ai.toolsets import AbstractToolset
from pydantic_ai.ui.vercel_ai.response_types import (
    BaseChunk,
    ErrorChunk,
    TextDeltaChunk,
    TextEndChunk,
    TextStartChunk,
    ToolOutputErrorChunk,
)
from pydantic_ai.usage import RunUsage, UsageLimits

from strategist.ai.agents.tool_declarations import REFERENCE_READS
from strategist.ai.capabilities.metering import SpendMeter
from strategist.ai.capabilities.telemetry import TurnDiagnostics
from strategist.ai.graph._code_execution_stream import CodeExecutionStreamTranslator
from strategist.ai.graph._explore_run import ExploreRun
from strategist.ai.graph._explore_turn import ExploreTurn, explore_park
from strategist.ai.graph._lead_card_hold import CardHold
from strategist.ai.graph._lead_facts import preview_the_facts, show_the_facts
from strategist.ai.graph._lead_stops import (
    RunStop,
    fallback_prose,
    guard_stop_of,
    loop_stop_prose,
    noting_a_provider_failure,
    run_stop_reply,
    strategy_change,
)
from strategist.ai.graph._reply_stream import (
    ExploreReplyGate,
    ReplyStream,
    admitted,
)
from strategist.ai.graph.state import PipelineState
from strategist.ai.lead.deps import LeadDeps
from strategist.ai.single.code_execution import (
    prepare_sandbox_files,
    supports_code_execution,
)
from strategist.ai.single.model import LeadModelContext
from strategist.ai.single.shared_pins import ExploreAgent
from strategist.domain.reply_note import render_note
from strategist.platform.model_keys import is_mock_deployment
from strategist.platform.sandbox_files import delete_sandbox_files

type RunEvent = AgentStreamEvent | AgentRunResultEvent[str | DeferredToolRequests]


@dataclass(frozen=True, kw_only=True)
class StreamConfig:
    agent: ExploreAgent
    deps: LeadDeps
    turn: ExploreTurn
    model: LeadModelContext
    meter: SpendMeter
    diagnostics: TurnDiagnostics
    phase: str
    held: Callable[[LeadDeps], bool]
    compaction_tokens: int
    usage_limits: UsageLimits
    extra_toolsets: Sequence[AbstractToolset[LeadDeps]] = ()


def absorb_result(
    event: AgentRunResultEvent[str | DeferredToolRequests],
    config: StreamConfig,
    run: ExploreRun,
) -> None:
    output = event.result.output
    run.output = output
    run.result_messages = list(event.result.all_messages())
    if isinstance(output, DeferredToolRequests):
        run.parked = explore_park(
            output,
            config.deps,
            run.result_messages,
            phase=config.phase,
        )


def _emit_input_breach(writer: Any, breach: ToolInputBreach | None) -> None:
    if breach is None:
        return
    emit_chunk(
        writer,
        ToolOutputErrorChunk(
            tool_call_id=breach.tool_call_id,
            error_text=breach.message,
        ),
    )


def _build_capabilities(
    config: StreamConfig,
    run: ExploreRun,
    *,
    code_enabled: bool,
) -> list[Any]:
    capabilities: list[Any] = [
        RepetitionGuard(guard=config.deps.tool_repetition_guard),
        config.meter.on(config.model.model_id),
        config.diagnostics,
        context_compaction(
            target_tokens=config.compaction_tokens,
            reference_tools=REFERENCE_READS,
        ),
        run.tap,
        ForeignCallsAsText(),
    ]
    if (
        code_enabled
        and not is_mock_deployment()
        and supports_code_execution(config.model.model_id)
    ):
        deps = config.deps

        def _code_execution_tool(_ctx: Any) -> CodeExecutionTool:
            return CodeExecutionTool(files=list(deps.sandbox_files) or None)

        capabilities.append(NativeTool(_code_execution_tool))
    return capabilities


async def _drive_stream_events(
    config: StreamConfig,
    run: ExploreRun,
    writer: Any,
    input_guard: ToolInputStreamGuard,
    usage: RunUsage,
) -> AsyncGenerator[RunEvent]:
    deps, turn = config.deps, config.turn
    guard = deps.tool_repetition_guard
    code_translator = CodeExecutionStreamTranslator(model_id=config.model.model_id)
    code_enabled = deps.state.code_execution_enabled
    try:
        async with prepare_sandbox_files(
            turn.prompt,
            model_id=config.model.model_id,
            enabled=code_enabled,
            user_parts=deps.state.user_parts,
        ) as (prepared_prompt, uploaded_files):
            deps.sandbox_model_id = config.model.model_id
            deps.sandbox_files = list(uploaded_files)
            deps.sandbox_initial_file_ids = {f.file_id for f in uploaded_files}
            capabilities = _build_capabilities(config, run, code_enabled=code_enabled)
            try:
                async with config.agent.run_stream_events(
                    prepared_prompt,
                    deps=deps,
                    message_history=turn.history,
                    deferred_tool_results=turn.results,
                    toolsets=list(config.extra_toolsets) or None,
                    capabilities=capabilities,
                    usage_limits=config.usage_limits,
                    usage=usage,
                ) as events:
                    async for event in events:
                        run.capture.note_model_output(event)
                        if isinstance(event, AgentRunResultEvent):
                            absorb_result(event, config, run)
                            yield event
                            continue
                        if await code_translator.intercept(event, writer):
                            continue
                        breach = input_guard.check(event)
                        if breach is not None:
                            run.stop = RunStop(breach.user_reply, resumable=False)
                            return
                        yield event
                        guard_stop = guard_stop_of(event, guard)
                        if guard_stop is not None:
                            run.stop = RunStop(
                                loop_stop_prose(guard_stop), resumable=False
                            )
                            return
            finally:
                extra = [
                    f
                    for f in deps.sandbox_files
                    if f.file_id not in deps.sandbox_initial_file_ids
                ]
                await delete_sandbox_files(config.model.model_id, extra)
    except (UsageLimitExceeded, UnexpectedModelBehavior) as exc:
        run.stop = run_stop_reply(
            exc,
            deps,
            usage,
            config.usage_limits,
            run.capture.refusals,
        )


async def stream_explore_run(
    config: StreamConfig, run: ExploreRun, writer: Any
) -> tuple[CardHold, ReplyStream]:
    deps, turn = config.deps, config.turn
    input_guard = ToolInputStreamGuard()
    hold = CardHold(resumed={hint.tool_call_id for hint in turn.hints})
    reply = ReplyStream(
        show_facts=partial(preview_the_facts, writer, deps, run.capture),
        name="explore-reply",
    )
    gate = ExploreReplyGate(
        reply=reply, accepted=run.answered, held=partial(config.held, deps)
    )
    emitter = PhaseStreamEmitter(
        message_id=str(uuid4()),
        deferred_hints=list(turn.hints),
        prompt_message_id=turn.prompt_message_id,
    )
    usage = RunUsage()

    with config.model.override:
        event_stream = _drive_stream_events(config, run, writer, input_guard, usage)
        async for chunk in emitter.chunks(
            noting_a_provider_failure(event_stream, run.capture)
        ):
            if isinstance(chunk, ErrorChunk):
                run.capture.run_error = chunk.error_text
            for written in admitted(gate, hold, chunk):
                emit_chunk(writer, written)
        _emit_input_breach(writer, input_guard.breach)
    return hold, reply


def _reply_of(state: PipelineState, run: ExploreRun) -> str | None:
    answered = run.answered()
    if answered is not None:
        return answered
    if run.parked is not None:
        return None
    if run.stop is not None:
        return run.stop.reply
    return fallback_prose(run.capture, change=strategy_change(state))


def _text_chunks(text: str) -> list[BaseChunk]:
    text_id = f"explore-reply-{uuid4()}"
    return [
        TextStartChunk(id=text_id),
        TextDeltaChunk(id=text_id, delta=text),
        TextEndChunk(id=text_id),
    ]


def show_the_reply(
    writer: Any,
    deps: LeadDeps,
    run: ExploreRun,
    shown: tuple[CardHold, ReplyStream],
) -> str:
    """Write what the stream left unwritten and return the reply text shown."""
    hold, reply = shown
    output = _reply_of(deps.state, run)
    if not hold.holds_a_card() and not output:
        return ""
    facts = show_the_facts(writer, deps, run.capture)
    note = render_note(output, facts) if output else ""
    cards = hold.release(facts, deps.state.domain.open_questions)
    unshown = _text_chunks(note) if note and output != reply.shown else []
    for chunk in [*unshown, *cards]:
        emit_chunk(writer, chunk)
    said = [c.delta for c in cards if isinstance(c, TextDeltaChunk)]
    return " ".join([note, *said] if note else said)


__all__ = ["StreamConfig", "show_the_reply", "stream_explore_run"]
