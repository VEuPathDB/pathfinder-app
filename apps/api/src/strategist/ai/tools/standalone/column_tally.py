"""The Lead tool that counts one catalog search's records by each value of one
column, without a step."""

from __future__ import annotations

from assistant_core.graph.tool_summary import with_summary
from pydantic_ai import RunContext
from pydantic_ai.exceptions import ModelRetry
from pydantic_ai.messages import ToolReturn
from pydantic_ai.ui.vercel_ai.response_types import DataChunk

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.tools.standalone.graph_helpers import counted_noun
from strategist.ai.tools.standalone.search_reads import resolved_search
from strategist.services.experiment.column_tally import (
    ColumnTally,
    ColumnTallyRefusedError,
    TallyOnly,
    run_column_tally,
)
from strategist.services.experiment.variant_comparison import VariantInput


def tally_result(tally: ColumnTally) -> str:
    top = tally.rows[0] if tally.rows else None
    most = "" if top is None else f", most {top.value} ({top.count:,})"
    return f"{tally.distinct:,} values{most}"


def tally_action(tally: ColumnTally) -> str:
    return f"Counted {tally.fact().heading(tally.result_step_id)}"


async def count_by_column(
    ctx: RunContext[LeadDeps],
    search: VariantInput,
    record_type: str,
    column: str,
    only: TallyOnly | None = None,
) -> ToolReturn[ColumnTally]:
    """Count one catalog search's records by each value of one column. Read-only.

    This answers "which <value> has the most <records>" and "how many <records>
    per <value>": the site's own column reporter counts the whole result in one
    request, and no step is added. ``only`` keeps only the rows whose
    ``column`` is one of its ``values`` before the count, for example the
    RNA-Seq datasets (``newcategory`` is ``RNASeq``) counted by organism
    (``organism_prefix``). A value that lists several entries counts as
    one value of its own. The table shows every count. A column the site
    cannot count is refused with the columns it can.

    Args:
        search: The search, its parameter values and a short ``label``.
        record_type: The record type the search returns: ``transcript`` for
            genes, ``dataset`` for datasets. A search name the catalog does not
            list is looked up among this record type's searches.
        column: The column whose values are counted.
        only: The column and its values that keep the rows counted.
    """
    spec = await resolved_search(ctx, search, record_type=record_type)
    try:
        tally = await run_column_tally(
            ctx.deps.site_id,
            spec,
            column,
            only,
            record_noun=counted_noun(spec.record_type),
        )
    except ColumnTallyRefusedError as refused:
        raise ModelRetry(str(refused)) from refused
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
