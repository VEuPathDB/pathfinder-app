from __future__ import annotations

from assistant_core.graph.tool_summary import with_summary
from pydantic_ai import RunContext
from pydantic_ai.messages import ToolReturn

from strategist.ai.capabilities.site_reads import read_in_time
from strategist.ai.lead.deps import LeadDeps
from strategist.ai.tools.standalone._result_step import (
    columns_named_or_retried,
    held_result_step,
    result_named,
)
from strategist.ai.tools.standalone.results import READ_DEADLINE_SECONDS
from strategist.domain.count_words import counted_records
from strategist.services.export.step_report import StepRows, read_step_rows


async def read_result_table(
    ctx: RunContext[LeadDeps],
    wdk_step_id: int | None = None,
    columns: list[str] | None = None,
) -> ToolReturn[StepRows]:
    """Read the rows of a result's table: each record's id and its columns. Read-only.

    Use it to say what a result's genes are, such as their product names. The
    rows are the first records in the site's order, at most 300; ``total`` is
    how many the result holds and ``complete`` whether every one was read. A
    cell over 200 characters is cut, and says where.

    Args:
        wdk_step_id: A built step of this conversation's strategy. Leave it out
            for the strategy's result.
        columns: The columns to read, by the site's names as list_record_columns
            lists them, such as gene_product; never guess one. Leave it out for
            the columns the site shows for the result.
    """
    step = held_result_step(ctx, wdk_step_id)
    with columns_named_or_retried():
        table = await read_in_time(
            "read_result_table",
            f"step {step}",
            lambda: read_step_rows(ctx.deps.site_id, step, columns or ()),
            budget_seconds=READ_DEADLINE_SECONDS,
        )
    ctx.deps.turn_markers.record_listed_genes(step, table.gene_ids)
    return with_summary(
        table,
        action=f"Read the table of {result_named(ctx.deps.strategy_session, step)}",
        result=f"{len(table.rows):,} of {counted_records(table.total, table.record_class)}",
        ctx=ctx,
        status="ok" if table.rows else "empty",
    )


__all__ = ["read_result_table"]
