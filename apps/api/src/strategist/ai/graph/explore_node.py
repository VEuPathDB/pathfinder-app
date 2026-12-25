"""Single-agent graph node executing turns with explore, build, and sandbox tools."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Literal, Protocol

from assistant_core.graph.emit import emit_chunk
from assistant_core.graph.stream_events import turn_status_event
from assistant_core.memory.schemas import MemoryValue
from langgraph.config import get_stream_writer
from langgraph.runtime import Runtime
from langgraph.types import Command

from strategist.ai.capabilities.metering import spend_charged_on_exit
from strategist.ai.capabilities.telemetry import TurnDiagnostics, build_turn_telemetry
from strategist.ai.graph._explore_run import ExploreRun, turn_meter
from strategist.ai.graph._explore_stream import (
    StreamConfig,
    show_the_reply,
    stream_explore_run,
)
from strategist.ai.graph._explore_turn import (
    explore_exchange,
    explore_state_delta,
    record_explore_turn,
)
from strategist.ai.graph._lead_memory import memory_index, retrieve_memories
from strategist.ai.graph._result_preview import show_a_changed_result
from strategist.ai.graph.arrival import record_the_strategy_found
from strategist.ai.graph.runtime import Context
from strategist.ai.graph.state import PipelineState
from strategist.ai.graph.stream_events import recalled_memories_event
from strategist.ai.graph.turn_node import turn_node
from strategist.ai.lead.deps import LeadDeps
from strategist.ai.lead.linked_pages import read_linked_pages
from strategist.ai.lead.scripted_scope import bind_scripted_scope
from strategist.ai.lead.turn_budget import lead_usage_limits
from strategist.ai.single.agent import a_check_may_send_back, build_single_agent
from strategist.ai.single.follow_up_generator import (
    FollowUpRun,
    maybe_offer_post_reply_follow_ups,
)
from strategist.ai.single.model import resolve_explore_model_context
from strategist.ai.single.shared_pins import ExploreAgent
from strategist.domain.modes import SINGLE_PHASE
from strategist.domain.strategy.draft import DraftWorkspace
from strategist.domain.strategy.draft_checkpoint import restore_draft_workspace
from strategist.platform.model_catalog import compaction_target
from strategist.platform.model_keys import turn_paid_by
from strategist.platform.tiers import EXPLORE_ROLE
from strategist.services.strategies.session_factory import (
    refuse_a_build_on_an_unreadable_plan,
)

_FINALIZE: Literal["finalize_turn"] = "finalize_turn"


class ExploreNode(Protocol):
    def __call__(
        self,
        state: PipelineState,
        *,
        runtime: Runtime[Context],
    ) -> Awaitable[Command[Literal["finalize_turn"]]]: ...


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


@dataclass(frozen=True)
class _Seat:
    build_agent: Callable[[], ExploreAgent]
    phase: str
    held: Callable[[LeadDeps], bool]


def restored_drafts(state: PipelineState, *, fresh: bool) -> DraftWorkspace:
    """Keep prior draft handles only when resuming a parked pause in this turn."""
    return (
        DraftWorkspace()
        if fresh
        else restore_draft_workspace(state.domain.parked_drafts)
    )


async def _run_explore_turn(
    state: PipelineState, runtime: Runtime[Context], seat: _Seat
) -> Command[Literal["finalize_turn"]]:
    writer = get_stream_writer()
    context = runtime.context
    refuse_a_build_on_an_unreadable_plan(context.strategy_session)
    turn = record_explore_turn(state)
    fresh = turn.answered is None
    if fresh:
        memories, linked_pages = await asyncio.gather(
            _recalled(state, runtime, writer),
            read_linked_pages(state.user_prompt),
        )
    else:
        memories = list(state.retrieved_memories)
        linked_pages = await read_linked_pages(state.user_prompt)
    deps = LeadDeps(
        state=state,
        runtime=context,
        retrieved_memories=memories,
        linked_pages=linked_pages,
        drafts=restored_drafts(state, fresh=fresh),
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
        code_execution_enabled=state.code_execution_enabled,
    )
    bind_scripted_scope(context.site_id, state.user_prompt)
    emit_chunk(
        writer,
        turn_status_event(
            label="Thinking...", waiting_on_llm=True, model=model.model_id
        ),
    )

    run = ExploreRun(stored=state.thread_messages_json, resumed=turn.answered)
    run.capture.lead_model = model.model_id
    run.capture.lead_reasoning_effort = model.reasoning_effort
    meter = turn_meter(state, context.db_session_factory, writer, run.capture)
    diagnostics = TurnDiagnostics()
    try:
        async with spend_charged_on_exit(
            meter.absorb, meter.charge, on_embedding=meter.add_embedding_tokens
        ):
            shown = await stream_explore_run(
                StreamConfig(
                    agent=agent,
                    deps=deps,
                    turn=turn,
                    model=model,
                    meter=meter,
                    diagnostics=diagnostics,
                    phase=seat.phase,
                    held=seat.held,
                    compaction_tokens=compaction_target(model.model_id),
                    usage_limits=lead_usage_limits(),
                ),
                run,
                writer,
            )
            reply = show_the_reply(writer, deps, run, shown)
            await maybe_offer_post_reply_follow_ups(
                deps,
                writer=writer,
                reply=reply,
                run=FollowUpRun(
                    model_id=model.model_id,
                    meter=meter,
                    halted=run.parked is not None or run.stop is not None,
                ),
            )
            show_a_changed_result(
                writer,
                context.strategy_session,
                state.turn_markers,
                state.conversation_id,
            )
            state.domain.record_exchange(
                explore_exchange(
                    state, reply=reply, parked=run.parked, answered=turn.answered
                )
            )
    except asyncio.CancelledError:
        return Command(goto=_FINALIZE, update=run.history_delta(cancelled=True))
    telemetry = build_turn_telemetry(
        meter=meter,
        diagnostics=diagnostics,
        model_id=model.model_id,
        reasoning_effort=model.reasoning_effort,
        paid_by=turn_paid_by(model.model_id),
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
        **run.history_delta(),
        "turn_telemetry": telemetry,
    }
    return Command(goto=_FINALIZE, update=delta)


def make_explore_node(
    build_agent: Callable[[], ExploreAgent] = build_single_agent,
    phase: str = SINGLE_PHASE,
) -> ExploreNode:
    seat = _Seat(
        build_agent=build_agent,
        phase=phase,
        held=a_check_may_send_back,
    )

    @turn_node
    async def explore_node(
        state: PipelineState, *, runtime: Runtime[Context]
    ) -> Command[Literal["finalize_turn"]]:
        return await _run_explore_turn(state, runtime, seat)

    return explore_node


__all__ = ["ExploreNode", "make_explore_node", "restored_drafts"]
