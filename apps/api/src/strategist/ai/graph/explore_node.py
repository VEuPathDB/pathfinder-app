from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator, Awaitable, Callable
from dataclasses import dataclass, field
from functools import partial
from typing import Any, Literal, Protocol
from uuid import uuid4

from assistant_core.capabilities.repetition_guard import RepetitionGuard
from assistant_core.conversation.history import context_compaction
from assistant_core.conversation.vercel_adapter import PhaseStreamEmitter
from assistant_core.graph.emit import emit_chunk, emit_turn_usage
from assistant_core.graph.stream_events import turn_status_event
from assistant_core.graph.thread_history import ForeignCallsAsText, RunMessagesTap
from assistant_core.graph.turn_state import (
    PendingApproval,
    PendingDurableCall,
)
from assistant_core.memory.schemas import MemoryValue
from langgraph.config import get_stream_writer
from langgraph.runtime import Runtime
from langgraph.types import Command
from pydantic_ai import AgentRunResultEvent
from pydantic_ai.exceptions import UnexpectedModelBehavior, UsageLimitExceeded
from pydantic_ai.messages import AgentStreamEvent, ModelMessage
from pydantic_ai.tools import DeferredToolRequests
from pydantic_ai.ui.vercel_ai.response_types import (
    BaseChunk,
    ErrorChunk,
    TextDeltaChunk,
    TextEndChunk,
    TextStartChunk,
)
from pydantic_ai.usage import RunUsage

from strategist.ai.agents.tool_declarations import REFERENCE_READS
from strategist.ai.capabilities.metering import (
    SpendMeter,
    charge_spend,
    spend_charged_on_exit,
)
from strategist.ai.explore.explore_agent import (
    ExploreAgent,
    build_explore_agent,
    explore_may_send_back,
)
from strategist.ai.explore.explore_model import (
    LeadModelContext,
    resolve_explore_model_context,
)
from strategist.ai.graph._explore_turn import (
    ExploreTurn,
    explore_exchange,
    explore_park,
    explore_state_delta,
    history_delta,
    record_explore_turn,
)
from strategist.ai.graph._lead_capture import LeadRunCapture, emit_lead_usage
from strategist.ai.graph._lead_card_hold import CardHold
from strategist.ai.graph._lead_facts import preview_the_facts, show_the_facts
from strategist.ai.graph._lead_memory import memory_index, retrieve_memories
from strategist.ai.graph._lead_stops import (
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
from strategist.ai.graph._result_preview import show_a_changed_result
from strategist.ai.graph.arrival import record_the_strategy_found
from strategist.ai.graph.runtime import Context
from strategist.ai.graph.state import PipelineState
from strategist.ai.graph.stream_events import (
    recalled_memories_event,
    turn_route_event,
)
from strategist.ai.graph.turn_node import turn_node
from strategist.ai.lead.deps import LeadDeps
from strategist.ai.lead.lead_memory_tools import ask_about_the_preferences
from strategist.ai.lead.linked_pages import read_linked_pages
from strategist.ai.lead.scripted_scope import bind_scripted_scope
from strategist.ai.lead.turn_budget import lead_usage_limits
from strategist.ai.single.agent import a_check_may_send_back
from strategist.ai.single.rows import follow_ups_event
from strategist.domain.modes import (
    EXPLORE_PHASE,
    SINGLE_PHASE,
    route_of_parked_phase,
)
from strategist.domain.reply_note import render_note
from strategist.platform.model_catalog import compaction_target
from strategist.platform.tiers import EXPLORE_ROLE
from strategist.services.strategies.session_factory import (
    refuse_a_build_on_an_unreadable_plan,
)

_FINALIZE: Literal["finalize_turn"] = "finalize_turn"

type _RunEvent = AgentStreamEvent | AgentRunResultEvent[str | DeferredToolRequests]


class ExploreNode(Protocol):
    def __call__(
        self,
        state: PipelineState,
        *,
        runtime: Runtime[Context],
    ) -> Awaitable[Command[Literal["finalize_turn"]]]: ...


@dataclass
class _ExploreRun:
    output: str | DeferredToolRequests | None = None
    parked: PendingApproval | PendingDurableCall | None = None
    stop: str = ""
    stopped: bool = False
    capture: LeadRunCapture = field(default_factory=LeadRunCapture)
    tap: RunMessagesTap = field(default_factory=RunMessagesTap)
    result_messages: list[ModelMessage] | None = None

    def answered(self) -> str | None:
        return self.output if isinstance(self.output, str) and self.output else None

    def history(self) -> list[ModelMessage] | None:
        if self.parked is not None:
            return None
        if self.result_messages is not None:
            return self.result_messages
        return self.tap.messages or None


async def _recalled(
    state: PipelineState, runtime: Runtime[Context], writer: Any
) -> list[MemoryValue]:
    stored, index = await asyncio.gather(
        retrieve_memories(state, runtime), memory_index(state, runtime)
    )
    state.domain.memory_index = index
    fresh = state.domain.memories_to_show(stored)
    if fresh:
        emit_chunk(writer, recalled_memories_event(memories=fresh))
    return [s.value for s in stored]


def _absorb(
    event: AgentRunResultEvent[str | DeferredToolRequests],
    stream: _Stream,
    run: _ExploreRun,
    writer: Any,
) -> None:
    output = event.result.output
    run.output = output
    run.result_messages = list(event.result.all_messages())
    if isinstance(output, DeferredToolRequests):
        ask_about_the_preferences(output, writer)
        run.parked = explore_park(
            output,
            stream.deps,
            run.result_messages,
            phase=stream.phase,
        )


@dataclass(frozen=True, kw_only=True)
class _Stream:
    agent: ExploreAgent
    deps: LeadDeps
    turn: ExploreTurn
    model: LeadModelContext
    meter: SpendMeter
    phase: str
    held: Callable[[LeadDeps], bool]


async def _stream(
    stream: _Stream, run: _ExploreRun, writer: Any
) -> tuple[CardHold, ReplyStream]:
    deps, turn = stream.deps, stream.turn
    guard = deps.tool_repetition_guard
    hold = CardHold(resumed={hint.tool_call_id for hint in turn.hints})
    reply = ReplyStream(
        show_facts=partial(preview_the_facts, writer, deps, run.capture),
        name="explore-reply",
    )
    gate = ExploreReplyGate(
        reply=reply, accepted=run.answered, held=partial(stream.held, deps)
    )
    emitter = PhaseStreamEmitter(
        message_id=str(uuid4()),
        deferred_hints=list(turn.hints),
        prompt_message_id=turn.prompt_message_id,
    )

    usage = RunUsage()
    limits = lead_usage_limits()

    async def _events() -> AsyncGenerator[_RunEvent]:
        try:
            async with stream.agent.run_stream_events(
                turn.prompt,
                deps=deps,
                message_history=turn.history,
                deferred_tool_results=turn.results,
                capabilities=[
                    RepetitionGuard(guard=guard),
                    stream.meter.on(stream.model.model_id),
                    context_compaction(
                        target_tokens=compaction_target(stream.model.model_id),
                        reference_tools=REFERENCE_READS,
                    ),
                    run.tap,
                    ForeignCallsAsText(),
                ],
                usage_limits=limits,
                usage=usage,
            ) as events:
                async for event in events:
                    run.capture.note_model_output(event)
                    if isinstance(event, AgentRunResultEvent):
                        _absorb(event, stream, run, writer)
                    yield event
                    guard_stop = guard_stop_of(event, guard)
                    if guard_stop is not None:
                        run.stop = loop_stop_prose(guard_stop)
                        return
        except (UsageLimitExceeded, UnexpectedModelBehavior) as exc:
            run.stop = run_stop_reply(
                exc,
                deps,
                usage,
                limits,
                run.capture.refusals,
                explore=stream.phase == EXPLORE_PHASE,
            )
            run.stopped = isinstance(exc, UsageLimitExceeded)

    with stream.model.override:
        async for chunk in emitter.chunks(
            noting_a_provider_failure(_events(), run.capture)
        ):
            if isinstance(chunk, ErrorChunk):
                run.capture.run_error = chunk.error_text
            for written in admitted(gate, hold, chunk):
                emit_chunk(writer, written)
    return hold, reply


def _reply_of(state: PipelineState, run: _ExploreRun) -> str | None:
    answered = run.answered()
    if answered is not None:
        return answered
    if run.parked is not None:
        return None
    return run.stop or fallback_prose(run.capture, change=strategy_change(state))


def _text_chunks(text: str) -> list[BaseChunk]:
    text_id = f"explore-reply-{uuid4()}"
    return [
        TextStartChunk(id=text_id),
        TextDeltaChunk(id=text_id, delta=text),
        TextEndChunk(id=text_id),
    ]


def _show_the_reply(
    writer: Any,
    deps: LeadDeps,
    run: _ExploreRun,
    shown: tuple[CardHold, ReplyStream],
) -> str:
    """Write what the stream left unwritten: the facts as settled, a reply it
    did not show, and the held cards. Returns the reply text the turn shows."""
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


def _offer_explore_rows(
    writer: Any, deps: LeadDeps, parked: PendingApproval | PendingDurableCall | None
) -> None:
    domain = deps.state.domain
    if parked is not None:
        return
    store = domain.follow_ups
    domain.follow_ups = store.offered(
        store.explore_offer(
            domain.proposed_readings(), domain.turn_markers.questions_offered
        )
    )
    if domain.follow_ups.rows:
        emit_chunk(writer, follow_ups_event(domain.follow_ups))


@dataclass(frozen=True)
class _Seat:
    build_agent: Callable[[], ExploreAgent]
    phase: str
    held: Callable[[LeadDeps], bool]


async def _run_explore_turn(
    state: PipelineState, runtime: Runtime[Context], seat: _Seat
) -> Command[Literal["finalize_turn"]]:
    writer = get_stream_writer()
    context = runtime.context
    if seat.phase == SINGLE_PHASE:
        refuse_a_build_on_an_unreadable_plan(context.strategy_session)
    turn = record_explore_turn(state)
    fresh = turn.answered is None
    if not fresh:
        emit_chunk(writer, turn_route_event(route_of_parked_phase(seat.phase)))
    memories = (
        await _recalled(state, runtime, writer)
        if fresh
        else list(state.retrieved_memories)
    )
    deps = LeadDeps(
        state=state,
        runtime=context,
        retrieved_memories=memories,
        linked_pages=await read_linked_pages(state.user_prompt),
    )
    if fresh:
        state.domain.record_request_text(state.user_prompt)
        await record_the_strategy_found(
            state.turn_markers, context, state.conversation_id
        )
    agent = seat.build_agent()
    model = resolve_explore_model_context(
        agent,
        model_override=context.phase_models.get(EXPLORE_ROLE),
        reasoning_effort=context.phase_reasoning.get(EXPLORE_ROLE),
    )
    bind_scripted_scope(context.site_id, state.user_prompt)
    emit_chunk(
        writer,
        turn_status_event(
            label="Thinking...", waiting_on_llm=True, model=model.model_id
        ),
    )
    meter = SpendMeter()
    run = _ExploreRun()
    run.capture.lead_model = model.model_id
    run.capture.lead_reasoning_effort = model.reasoning_effort
    charge = partial(
        charge_spend,
        context.db_session_factory,
        user_id=state.user_id,
        spent=meter.spent,
    )
    try:
        async with spend_charged_on_exit(meter.absorb, charge):
            shown = await _stream(
                _Stream(
                    agent=agent,
                    deps=deps,
                    turn=turn,
                    model=model,
                    meter=meter,
                    phase=seat.phase,
                    held=seat.held,
                ),
                run,
                writer,
            )
            reply = _show_the_reply(writer, deps, run, shown)
            show_a_changed_result(
                writer,
                context.strategy_session,
                state.turn_markers,
                state.conversation_id,
            )
            if seat.phase == EXPLORE_PHASE:
                _offer_explore_rows(writer, deps, run.parked)
            state.domain.record_exchange(
                explore_exchange(
                    state, reply=reply, parked=run.parked, answered=turn.answered
                )
            )
    except asyncio.CancelledError:
        return Command(
            goto=_FINALIZE, update=history_delta(run.history(), stopped=True)
        )
    delta = {
        **explore_state_delta(
            state,
            deps,
            parked=run.parked,
            answered=turn.answered,
            spent=meter,
            memories=memories,
        ),
        **history_delta(run.history(), stopped=run.stopped),
    }
    emit_turn_usage(
        writer, delta["turn_total_tokens"], str(delta["turn_total_cost_usd"])
    )
    emit_lead_usage(writer, run.capture, meter.tokens, str(meter.cost_usd))
    return Command(goto=_FINALIZE, update=delta)


def make_explore_node(
    build_agent: Callable[[], ExploreAgent] = build_explore_agent,
    phase: str = EXPLORE_PHASE,
) -> ExploreNode:
    seat = _Seat(
        build_agent=build_agent,
        phase=phase,
        held=a_check_may_send_back if phase == SINGLE_PHASE else explore_may_send_back,
    )

    @turn_node
    async def explore_node(
        state: PipelineState, *, runtime: Runtime[Context]
    ) -> Command[Literal["finalize_turn"]]:
        return await _run_explore_turn(state, runtime, seat)

    return explore_node


__all__ = ["ExploreNode", "make_explore_node"]
