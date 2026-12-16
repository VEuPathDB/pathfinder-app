from __future__ import annotations

from functools import partial
from typing import Any, Literal

from assistant_core.graph.emit import emit_chunk
from assistant_core.graph.stream_events import scratchpad_updated_event
from assistant_core.graph.turn_message import write_turn_message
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
from strategist.ai.capabilities.telemetry import merge_turn_telemetry
from strategist.ai.graph._lead_capture import turn_with_spend
from strategist.ai.graph.expression_store import held_by_handle
from strategist.ai.graph.runtime import Context
from strategist.ai.graph.state import PipelineState
from strategist.ai.graph.turn_records import ZeroResultStep
from strategist.domain.strategy.build_outcome import built_counts
from strategist.platform.langfuse.events import (
    TurnTelemetryEvent,
    record_turn_telemetry,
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
    next_state = turn_with_spend(state, meter, writer)
    merged = merge_turn_telemetry(next_state.turn_telemetry, meter=meter)
    if merged is not next_state.turn_telemetry:
        return next_state.model_copy(update={"turn_telemetry": merged})
    return next_state


def _zero_results(context: Context, state: PipelineState) -> list[ZeroResultStep]:
    session = context.strategy_session
    graph = session.get_graph(None)
    held = state.domain.model_copy(
        update={"zero_result_history": list(state.domain.zero_result_history)}
    )
    if graph is not None:
        held.record_zero_results(graph, built_counts(graph, session.sync_state))
    return held.zero_result_history


def _domain_update(context: Context | None, state: PipelineState) -> dict[str, object]:
    domain_update: dict[str, object] = {}
    if context is not None:
        zeroes = _zero_results(context, state)
        if zeroes != state.domain.zero_result_history:
            domain_update["zero_result_history"] = zeroes
    held = held_by_handle(state)
    if held.comparisons != state.domain.computed_comparisons:
        domain_update["computed_comparisons"] = held.comparisons
    if held.expressions != state.domain.written_expressions:
        domain_update["written_expressions"] = held.expressions
    return domain_update


def _emit_turn_telemetry(context: Context, state: PipelineState) -> None:
    telemetry = state.turn_telemetry
    if telemetry is None:
        return
    uncached = telemetry.input_uncached_tokens or 0
    cached = telemetry.cache_read_tokens or 0
    denom = uncached + cached
    cache_hit_pct = round(cached / denom * 100.0, 2) if denom > 0 else 0.0
    logger.info(
        "turn_telemetry",
        conversation_id=str(state.conversation_id),
        site_id=state.site_id,
        mode=state.mode,
        total_tokens=state.turn_total_tokens,
        cost_usd=str(state.turn_total_cost_usd),
        cache_hit_pct=cache_hit_pct,
        **telemetry.model_dump(exclude_none=True),
    )
    record_turn_telemetry(
        TurnTelemetryEvent(
            user_id=state.user_id,
            conversation_id=state.conversation_id,
            site_id=state.site_id,
            mode=state.mode,
            total_tokens=state.turn_total_tokens,
            cost_usd=str(state.turn_total_cost_usd),
            telemetry=telemetry,
        )
    )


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
            if compacted.turn_telemetry is not None:
                update["turn_telemetry"] = compacted.turn_telemetry
        state = compacted

    if runtime.context is not None:
        _emit_turn_telemetry(runtime.context, state)
        await write_turn_message(
            context=runtime.context,
            state=state,
        )

    domain_update = _domain_update(runtime.context, state)
    if domain_update:
        update["domain"] = state.domain.model_copy(update=domain_update)
    if state.focused_step is not None:
        update["focused_step"] = None
    return Command(goto=_END, update=update or None)
