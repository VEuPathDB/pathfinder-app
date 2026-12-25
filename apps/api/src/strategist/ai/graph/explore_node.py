"""Single-agent graph node executing turns with explore, build, and sandbox tools."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Literal, Protocol

from assistant_core.graph.emit import emit_chunk
from assistant_core.graph.stream_events import turn_status_event
from langgraph.config import get_stream_writer
from langgraph.runtime import Runtime
from langgraph.types import Command

from strategist.ai.capabilities.metering import spend_charged_on_exit
from strategist.ai.capabilities.telemetry import TurnDiagnostics
from strategist.ai.graph._explore_run import turn_meter
from strategist.ai.graph._explore_stream import StreamConfig, stream_explore_run
from strategist.ai.graph._turn_setup import (
    FINALIZE_NODE,
    TurnFinalization,
    finalize_turn_command,
    finish_turn_reply,
    prepare_turn,
    start_explore_run,
)
from strategist.ai.graph.runtime import Context
from strategist.ai.graph.state import PipelineState
from strategist.ai.graph.turn_node import turn_node
from strategist.ai.lead.deps import LeadDeps
from strategist.ai.lead.scripted_scope import bind_scripted_scope
from strategist.ai.lead.turn_budget import lead_usage_limits
from strategist.ai.single.agent import a_check_may_send_back, build_single_agent
from strategist.ai.single.model import resolve_explore_model_context
from strategist.ai.single.shared_pins import ExploreAgent
from strategist.domain.modes import SINGLE_PHASE
from strategist.platform.model_catalog import compaction_target
from strategist.platform.tiers import EXPLORE_ROLE


class ExploreNode(Protocol):
    def __call__(
        self,
        state: PipelineState,
        *,
        runtime: Runtime[Context],
    ) -> Awaitable[Command[Literal["finalize_turn"]]]: ...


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
    prepared = await prepare_turn(state, runtime, writer)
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

    run = start_explore_run(
        state.thread_messages_json, resumed=prepared.turn.answered, model=model
    )
    meter = turn_meter(state, context.db_session_factory, writer, run.capture)
    diagnostics = TurnDiagnostics()
    fin = TurnFinalization(
        state=state,
        context=context,
        deps=prepared.deps,
        turn=prepared.turn,
        model=model,
        meter=meter,
        diagnostics=diagnostics,
        memories=prepared.memories,
        writer=writer,
    )
    try:
        async with spend_charged_on_exit(
            meter.absorb, meter.charge, on_embedding=meter.add_embedding_tokens
        ):
            shown = await stream_explore_run(
                StreamConfig(
                    agent=agent,
                    deps=prepared.deps,
                    turn=prepared.turn,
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
            await finish_turn_reply(fin, run, shown)
    except asyncio.CancelledError:
        return Command(goto=FINALIZE_NODE, update=run.history_delta(cancelled=True))
    return finalize_turn_command(fin, run)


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


__all__ = ["ExploreNode", "make_explore_node"]
