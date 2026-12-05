from __future__ import annotations

from assistant_core.graph.tool_summary import count_noun, with_summary
from pydantic_ai import RunContext
from pydantic_ai.exceptions import ModelRetry
from pydantic_ai.messages import ToolReturn
from pydantic_ai.ui.vercel_ai.response_types import FileChunk
from veupathdb_mcp.records import UnknownNameError

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.tools.standalone._step_read import held_wdk_step
from strategist.ai.tools.standalone.export_models import ExportedFile
from strategist.services.evidence.gene_sets import get_gene_set
from strategist.services.export.links import (
    FileAsk,
    ResultAsk,
    gene_set_link,
    result_link,
)
from strategist.services.export.step_report import (
    MEDIA_TYPES,
    ReportFormat,
    ReportPlan,
    gene_set_step,
    plan_step_report,
)


async def _planned(site_id: str, wdk_step_id: int, ask: FileAsk) -> ReportPlan:
    try:
        return await plan_step_report(site_id, wdk_step_id, ask.columns)
    except UnknownNameError as refused:
        raise ModelRetry(str(refused)) from refused


async def _gene_set_file(
    ctx: RunContext[LeadDeps], gene_set_id: str, ask: FileAsk
) -> tuple[str, str, ReportPlan]:
    gene_set = await get_gene_set(gene_set_id, user_id=ctx.deps.user_id)
    if gene_set is None:
        msg = f"The researcher holds no gene set {gene_set_id}; list_gene_sets names theirs."
        raise ModelRetry(msg)
    if not gene_set.gene_ids:
        msg = f"The gene set {gene_set.name} holds no genes to export."
        raise ModelRetry(msg)
    step = await gene_set_step(gene_set)
    plan = await _planned(gene_set.site_id, step, ask)
    return gene_set.name, gene_set_link(gene_set_id, ask), plan


def _result_step(ctx: RunContext[LeadDeps], wdk_step_id: int | None) -> int:
    session = ctx.deps.strategy_session
    sync = session.sync_state
    step = wdk_step_id or (None if sync is None else sync.wdk_root_step_id)
    if step is None:
        msg = "This conversation has no strategy on the site yet, so it has no result to export."
        raise ModelRetry(msg)
    held_wdk_step(session, step)
    return step


async def _step_file(
    ctx: RunContext[LeadDeps], wdk_step_id: int | None, ask: FileAsk
) -> tuple[str, str, ReportPlan]:
    step = _result_step(ctx, wdk_step_id)
    plan = await _planned(ctx.deps.site_id, step, ask)
    asked = ResultAsk(format=ask.format, columns=ask.columns, step=wdk_step_id)
    link = result_link(ctx.deps.state.conversation_id, asked)
    return f"step {step}", link, plan


async def export_result(
    ctx: RunContext[LeadDeps],
    wdk_step_id: int | None = None,
    gene_set_id: str | None = None,
    output_format: ReportFormat = "csv",
    columns: list[str] | None = None,
) -> ToolReturn[ExportedFile]:
    """Make a file of a strategy step's records or of a saved gene set's genes.

    The file is the site's own tabular report, the one the site's download
    gives. It shows in the conversation as a download where this call ran,
    and its link makes a fresh file each time it is followed; the reply need
    not repeat it.

    Args:
        wdk_step_id: A built step of this conversation's strategy. Leave it and
            gene_set_id out for the strategy's result step.
        gene_set_id: A saved gene set, as list_gene_sets names it.
        output_format: csv or tsv.
        columns: The columns the researcher asks for, by the site's names as
            list_record_columns lists them; never guess one. The record id
            comes first on its own. Leave it out for the columns the site
            shows by default.
    """
    if gene_set_id is not None and wdk_step_id is not None:
        msg = "Name a step or a gene set, not both."
        raise ModelRetry(msg)
    ask = FileAsk(format=output_format, columns=columns or [])
    named, link, plan = (
        await _step_file(ctx, wdk_step_id, ask)
        if gene_set_id is None
        else await _gene_set_file(ctx, gene_set_id, ask)
    )
    count = plan.record_count
    return with_summary(
        ExportedFile(
            download_url=link,
            format=output_format,
            columns=list(plan.columns),
            record_count=count,
        ),
        action=f"Exported {named} as {output_format.upper()}",
        result=None if count is None else count_noun(count, "record"),
        ctx=ctx,
        extra=[FileChunk(url=link, media_type=MEDIA_TYPES[output_format])],
    )


__all__ = ["export_result"]
