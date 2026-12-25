"""Shared turn setup, run creation, and finalization for single and plan-execute nodes."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any, Literal

from assistant_core.graph.emit import emit_chunk
from assistant_core.graph.turn_state import ParkedCall
from assistant_core.memory.schemas import MemoryValue
from langgraph.runtime import Runtime
from langgraph.types import Command

from strategist.ai.capabilities.metering import SpendMeter
from strategist.ai.capabilities.telemetry import TurnDiagnostics, build_turn_telemetry
from strategist.ai.graph._explore_run import ExploreRun
from strategist.ai.graph._explore_stream import show_the_reply
from strategist.ai.graph._explore_turn import (
    ExploreTurn,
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
from strategist.ai.lead.deps import LeadDeps
from strategist.ai.lead.linked_pages import read_linked_pages
from strategist.ai.single.follow_up_generator import (
    FollowUpRun,
    maybe_offer_post_reply_follow_ups,
)
from strategist.ai.single.model import LeadModelContext
from strategist.domain.strategy.draft import DraftWorkspace
from strategist.domain.strategy.draft_checkpoint import restore_draft_workspace
from strategist.platform.model_keys import turn_paid_by
from strategist.services.strategies.session_factory import (
    refuse_a_build_on_an_unreadable_plan,
)

FINALIZE_NODE: Literal["finalize_turn"] = "finalize_turn"


def restored_drafts(state: PipelineState, *, fresh: bool) -> DraftWorkspace:
    """Keep prior draft handles only when resuming a parked pause in this turn."""
    return (
        DraftWorkspace()
        if fresh
        else restore_draft_workspace(state.domain.parked_drafts)
    )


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
class PreparedTurn:
    turn: ExploreTurn
    fresh: bool
    memories: list[MemoryValue]
    deps: LeadDeps


async def prepare_turn(
    state: PipelineState, runtime: Runtime[Context], writer: Any
) -> PreparedTurn:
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
    return PreparedTurn(turn=turn, fresh=fresh, memories=memories, deps=deps)


def start_explore_run(
    stored: str, *, resumed: ParkedCall | None, model: LeadModelContext
) -> ExploreRun:
    run = ExploreRun(stored=stored, resumed=resumed)
    run.capture.lead_model = model.model_id
    run.capture.lead_reasoning_effort = model.reasoning_effort
    return run


@dataclass(frozen=True)
class TurnFinalization:
    state: PipelineState
    context: Context
    deps: LeadDeps
    turn: ExploreTurn
    model: LeadModelContext
    meter: SpendMeter
    diagnostics: TurnDiagnostics
    memories: list[MemoryValue]
    writer: Any


async def finish_turn_reply(fin: TurnFinalization, run: ExploreRun, shown: Any) -> None:
    reply = show_the_reply(fin.writer, fin.deps, run, shown)
    await maybe_offer_post_reply_follow_ups(
        fin.deps,
        writer=fin.writer,
        reply=reply,
        run=FollowUpRun(
            model_id=fin.model.model_id,
            meter=fin.meter,
            halted=run.parked is not None or run.stop is not None,
        ),
    )
    show_a_changed_result(
        fin.writer,
        fin.context.strategy_session,
        fin.state.turn_markers,
        fin.state.conversation_id,
    )
    fin.state.domain.record_exchange(
        explore_exchange(
            fin.state, reply=reply, parked=run.parked, answered=fin.turn.answered
        )
    )


def finalize_turn_command(
    fin: TurnFinalization, run: ExploreRun
) -> Command[Literal["finalize_turn"]]:
    telemetry = build_turn_telemetry(
        meter=fin.meter,
        diagnostics=fin.diagnostics,
        model_id=fin.model.model_id,
        reasoning_effort=fin.model.reasoning_effort,
        paid_by=turn_paid_by(fin.model.model_id),
    )
    delta = {
        **explore_state_delta(
            fin.state,
            fin.deps,
            parked=run.parked,
            answered=fin.turn.answered,
            spent=fin.meter,
            memories=fin.memories,
        ),
        **run.history_delta(),
        "turn_telemetry": telemetry,
    }
    return Command(goto=FINALIZE_NODE, update=delta)


__all__ = [
    "FINALIZE_NODE",
    "PreparedTurn",
    "TurnFinalization",
    "finalize_turn_command",
    "finish_turn_reply",
    "prepare_turn",
    "restored_drafts",
    "start_explore_run",
]
