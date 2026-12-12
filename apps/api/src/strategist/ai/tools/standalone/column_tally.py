"""Consolidated column-tally tool covering both catalog searches and built steps."""

from __future__ import annotations

from typing import Annotated

from assistant_core.graph.tool_summary import with_summary
from pydantic import Field
from pydantic_ai import RunContext
from pydantic_ai.exceptions import ModelRetry
from pydantic_ai.messages import ToolReturn
from pydantic_ai.ui.vercel_ai.response_types import DataChunk
from veupathdb_mcp.wdk import DEFAULT_COLUMN_COUNT_TOP, MAX_COLUMN_COUNT_TOP

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.tools.standalone._step_read import held_wdk_step, read_as
from strategist.ai.tools.standalone.search_reads import build_search
from strategist.domain.count_words import counted_noun
from strategist.services.experiment.column_tally import (
    ColumnTally,
    ColumnTallyRefusedError,
    TallyOnly,
    run_column_tally,
)
from strategist.services.experiment.step_tally import CountedStep, run_step_tally
from strategist.services.experiment.variant_comparison import VariantInput
from strategist.services.strategies.result_list import result_list_url


def tally_result(tally: ColumnTally) -> str:
    top = tally.rows[0] if tally.rows else None
    most = "" if top is None else f", most {top.value} ({top.count:,})"
    return f"{tally.distinct:,} values{most}"


def tally_action(tally: ColumnTally) -> str:
    return f"Counted {tally.fact().heading(tally.result_step_id)}"


async def _tally_step(
    ctx: RunContext[LeadDeps], wdk_step_id: int, column: str, top: int
) -> ColumnTally:
    session = ctx.deps.strategy_session
    held_wdk_step(session, wdk_step_id)
    record_type, own_search = await read_as(session, wdk_step_id)
    sync = session.sync_state
    strategy_id = None if sync is None else sync.wdk_strategy_id
    step_url = (
        None
        if strategy_id is None
        else result_list_url(session.site_id, strategy_id, wdk_step_id)
    )
    refused = ctx.deps.refused_tally_columns.setdefault(wdk_step_id, set())
    try:
        tally = await run_step_tally(
            CountedStep(
                site_id=session.site_id,
                wdk_step_id=wdk_step_id,
                record_type=record_type,
                search_name=own_search or "",
                record_noun=counted_noun(record_type),
                step_url=step_url,
                refused=frozenset(refused),
            ),
            column,
            top,
        )
    except ColumnTallyRefusedError as refusal:
        refused.add(column)
        raise ModelRetry(str(refusal)) from refusal
    result_step_id = None if sync is None else sync.wdk_root_step_id
    return tally.model_copy(update={"result_step_id": result_step_id})


async def _tally_search(
    ctx: RunContext[LeadDeps],
    search: VariantInput,
    record_type: str,
    column: str,
    only: TallyOnly | None,
) -> ColumnTally:
    spec = await build_search(ctx, search, record_type=record_type)
    try:
        return await run_column_tally(
            ctx.deps.site_id,
            spec,
            column,
            only,
            record_noun=counted_noun(spec.record_type),
        )
    except ColumnTallyRefusedError as refused:
        raise ModelRetry(str(refused)) from refused


async def count_by_column(
    ctx: RunContext[LeadDeps],
    *,
    column: str,
    wdk_step_id: int | None = None,
    search: VariantInput | None = None,
    record_type: str | None = None,
    only: TallyOnly | None = None,
    top: Annotated[
        int, Field(ge=1, le=MAX_COLUMN_COUNT_TOP)
    ] = DEFAULT_COLUMN_COUNT_TOP,
) -> ToolReturn[ColumnTally]:
    """Count a built strategy step or a catalog search by each value of one column. Read-only.

    Pass either ``wdk_step_id`` (for a built step of this strategy) OR
    ``search`` + ``record_type`` (for a standalone catalog search without creating a
    step). List countable columns with ``list_columns`` first.

    Args:
        column: Column name to count by.
        wdk_step_id: WDK step ID of a built step of this strategy.
        search: Standalone catalog search name, parameters, and short label.
        record_type: Record type returned by ``search`` (e.g. ``'transcript'``).
        only: Optional pre-filter for standalone catalog searches.
        top: Max distinct values returned when counting a step (1 to 200).
    """
    if wdk_step_id is not None and search is not None:
        msg = "Pass either wdk_step_id or search + record_type, not both."
        raise ModelRetry(msg)
    if wdk_step_id is not None:
        tally = await _tally_step(ctx, wdk_step_id, column, top)
    elif search is not None and record_type is not None:
        tally = await _tally_search(ctx, search, record_type, column, only)
    else:
        msg = (
            "Pass wdk_step_id (to count a strategy step) or both search and "
            "record_type (to count a catalog search)."
        )
        raise ModelRetry(msg)
    ctx.deps.state.turn_markers.record_tally(tally.fact())
    chunk = DataChunk(
        type="data-column-tally", data=tally.model_dump(by_alias=True, mode="json")
    )
    return with_summary(
        tally,
        action=tally_action(tally),
        result=tally_result(tally),
        ctx=ctx,
        extra=[chunk],
    )


__all__ = ["count_by_column", "tally_action", "tally_result"]
