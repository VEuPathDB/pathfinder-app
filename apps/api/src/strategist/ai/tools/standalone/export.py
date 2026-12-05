from __future__ import annotations

from assistant_core.graph.tool_summary import with_summary
from pydantic_ai import RunContext
from pydantic_ai.exceptions import ModelRetry
from pydantic_ai.messages import ToolReturn
from veupathdb_mcp.records import UnknownNameError

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.tools.standalone.export_models import ExportedFile
from strategist.domain.count_words import counted_records
from strategist.domain.result_line import TurnFile
from strategist.domain.strategy.combine_naming import step_label
from strategist.domain.strategy.session import NoResultStep, StrategySession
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
    return f"the gene set {gene_set.name}", gene_set_link(gene_set_id, ask), plan


def _step_named(session: StrategySession, step: int) -> str:
    held = session.held_wdk_step(step)
    sync = session.sync_state
    if held is None or (sync is not None and sync.wdk_root_step_id == step):
        return "the result"
    return step_label(held)


async def _named_columns(
    site_id: str, step: int, ask: FileAsk, plan: ReportPlan
) -> list[str]:
    if not ask.columns:
        return []
    shown = await _planned(site_id, step, FileAsk())
    return [] if shown.columns == plan.columns else ask.columns


async def _step_file(
    ctx: RunContext[LeadDeps], wdk_step_id: int | None, ask: FileAsk
) -> tuple[str, str, ReportPlan]:
    step = ctx.deps.strategy_session.result_step(wdk_step_id)
    match step:
        case NoResultStep(detail=detail):
            raise ModelRetry(detail)
    plan = await _planned(ctx.deps.site_id, step, ask)
    columns = await _named_columns(ctx.deps.site_id, step, ask, plan)
    asked = ResultAsk(format=ask.format, columns=columns, step=step)
    link = result_link(ctx.deps.state.conversation_id, asked)
    return _step_named(ctx.deps.strategy_session, step), link, plan


async def export_result(
    ctx: RunContext[LeadDeps],
    wdk_step_id: int | None = None,
    gene_set_id: str | None = None,
    output_format: ReportFormat = "csv",
    columns: list[str] | None = None,
) -> ToolReturn[ExportedFile]:
    """Make a file of a strategy step's records or of a saved gene set's genes.

    Call it only when the researcher asks for a file. The line under a changed
    strategy already offers its result as a download.

    The file is the site's own tabular report, the one the site's download
    gives. It shows as a download under the reply, and its link makes a fresh
    file each time it is followed; the reply need not repeat it.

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
    ctx.deps.turn_markers.record_file(
        TurnFile(url=link, media_type=MEDIA_TYPES[output_format])
    )
    return with_summary(
        ExportedFile(
            download_url=link,
            format=output_format,
            columns=list(plan.columns),
            record_count=count,
        ),
        action=f"Exported {named} as {output_format.upper()}",
        result=None if count is None else counted_records(count, plan.record_class),
        ctx=ctx,
    )


__all__ = ["export_result"]
