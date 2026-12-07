from __future__ import annotations

from functools import partial
from typing import Any, Literal
from uuid import UUID

from assistant_core.graph.emit import emit_chunk
from assistant_core.graph.stream_events import scratchpad_updated_event
from assistant_core.graph.turn_message import write_turn_message
from assistant_core.memory.deadline import memory_store_deadline
from assistant_core.memory.store import MemoryStore
from assistant_core.memory.tombstones import TombstoneRepository
from assistant_core.platform.logging import get_logger
from assistant_core.scratchpad.compactor import compact_scratchpad
from langgraph.runtime import Runtime
from langgraph.types import Command

from strategist.ai.agents.compactor import build_compactor_agent
from strategist.ai.capabilities.metering import (
    SpendMeter,
    charge_spend,
    spent_allowance,
)
from strategist.ai.graph._lead_capture import turn_with_spend
from strategist.ai.graph.expression_store import held_by_handle
from strategist.ai.graph.runtime import Context
from strategist.ai.graph.state import PipelineState
from strategist.ai.graph.turn_records import ZeroResultStep
from strategist.ai.lead.memory_candidates import collect_memory_candidates
from strategist.domain.strategy.build_outcome import built_counts
from strategist.services.conversations.message_ratings import (
    TurnMemories,
    write_turn_memories,
)

logger = get_logger(__name__)

_END: Literal["__end__"] = "__end__"


async def _compact_the_notes(
    context: Context, state: PipelineState, writer: Any
) -> PipelineState:
    """Compact the thread's notes, charging the run to its payer and to the turn.

    A failed compaction does not fail the turn; what its run spent is charged.
    """
    meter = SpendMeter(
        allowance=spent_allowance(context.db_session_factory, user_id=state.user_id)
    )
    try:
        compaction_run = await compact_scratchpad(
            conversation_id=state.conversation_id,
            db_session_factory=context.db_session_factory,
            agent=partial(build_compactor_agent, meter=meter),
        )
    except Exception:
        logger.exception("scratchpad compaction failed")
        compaction_run = None
    await charge_spend(
        context.db_session_factory, user_id=state.user_id, spent=meter.spent
    )
    if compaction_run is not None:
        emit_chunk(writer, scratchpad_updated_event())
    return turn_with_spend(state, meter, writer)


async def _write_the_notes(
    context: Context, state: PipelineState, *, turn_message_id: UUID | None
) -> bool:
    """Write the turn's memories. Returns whether they were written.

    The reply is on the wire before this runs, so a failure here is logged and
    the turn ends as it would without the notes.
    """
    if context.memory_store is None:
        return False
    try:
        session = context.strategy_session
        graph = session.get_graph(None)
        candidates = collect_memory_candidates(
            state, graph=graph, counts=built_counts(graph, session.sync_state)
        )
        async with memory_store_deadline("the memory auto-write"):
            await write_turn_memories(
                TurnMemories(
                    user_id=state.user_id,
                    conversation_id=state.conversation_id,
                    message_id=turn_message_id,
                    candidates=candidates,
                ),
                session_factory=context.db_session_factory,
                store=MemoryStore(store=context.memory_store),
                tombstones=TombstoneRepository(
                    session_factory=context.db_session_factory,
                ),
            )
    except Exception:
        logger.exception("the memory auto-write failed; the turn keeps its reply")
        return False
    return True


def _zero_results(context: Context, state: PipelineState) -> list[ZeroResultStep]:
    session = context.strategy_session
    graph = session.get_graph(None)
    held = state.domain.model_copy(
        update={"zero_result_history": list(state.domain.zero_result_history)}
    )
    if graph is not None:
        held.record_zero_results(graph, built_counts(graph, session.sync_state))
    return held.zero_result_history


def _domain_update(
    context: Context | None, state: PipelineState, *, notes_written: bool
) -> dict[str, object]:
    domain_update: dict[str, object] = {}
    if context is not None:
        zeroes = _zero_results(context, state)
        if zeroes != state.domain.zero_result_history:
            domain_update["zero_result_history"] = zeroes
    if notes_written and state.domain.created_gene_sets:
        # A note in the store is not offered again, so the per-turn write does
        # not grow with the thread.
        domain_update["created_gene_sets"] = []
    held = held_by_handle(state)
    if held.comparisons != state.domain.computed_comparisons:
        domain_update["computed_comparisons"] = held.comparisons
    if held.expressions != state.domain.written_expressions:
        domain_update["written_expressions"] = held.expressions
    return domain_update


async def finalize_turn_node(
    state: PipelineState, runtime: Runtime[Context]
) -> Command[Literal["__end__"]]:
    checked = state.turn_markers.strategy_checked
    update: dict[str, object] = {}
    if runtime.context is not None and checked:
        compacted = await _compact_the_notes(
            runtime.context, state, runtime.stream_writer
        )
        if compacted is not state:
            update["turn_total_tokens"] = compacted.turn_total_tokens
            update["turn_total_cost_usd"] = compacted.turn_total_cost_usd
        state = compacted

    turn_message_id: UUID | None = None
    if runtime.context is not None:
        turn_message_id = await write_turn_message(
            context=runtime.context,
            state=state,
        )

    notes_written = False
    if runtime.context is not None and (checked or state.domain.created_gene_sets):
        notes_written = await _write_the_notes(
            runtime.context, state, turn_message_id=turn_message_id
        )

    domain_update = _domain_update(runtime.context, state, notes_written=notes_written)
    if domain_update:
        update["domain"] = state.domain.model_copy(update=domain_update)
    return Command(goto=_END, update=update or None)
