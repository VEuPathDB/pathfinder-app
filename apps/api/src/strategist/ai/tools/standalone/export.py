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
from strategist.services.export import get_export_service
from strategist.services.export.step_report import (
    MEDIA_TYPES,
    TEMPORARY_RESULT_SECONDS,
    ReportFormat,
    export_step_report,
)


async def _gene_set_file(
    ctx: RunContext[LeadDeps], gene_set_id: str, output_format: ReportFormat
) -> tuple[str, ExportedFile, str]:
    gene_set = await get_gene_set(gene_set_id, user_id=ctx.deps.user_id)
    if gene_set is None:
        msg = f"The researcher holds no gene set {gene_set_id}; list_gene_sets names theirs."
        raise ModelRetry(msg)
    stored = await get_export_service().export_gene_set(gene_set, output_format)
    exported = ExportedFile(
        download_url=stored.url,
        format=output_format,
        columns=["gene_id"],
        record_count=len(gene_set.gene_ids),
        expires_in_seconds=stored.expires_in_seconds,
    )
    return gene_set.name, exported, count_noun(len(gene_set.gene_ids), "gene")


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
    ctx: RunContext[LeadDeps],
    wdk_step_id: int | None,
    output_format: ReportFormat,
    columns: list[str],
) -> tuple[str, ExportedFile, str | None]:
    step = _result_step(ctx, wdk_step_id)
    try:
        report = await export_step_report(
            ctx.deps.site_id, step, output_format=output_format, columns=columns
        )
    except UnknownNameError as refused:
        raise ModelRetry(str(refused)) from refused
    exported = ExportedFile(
        download_url=report.url,
        format=output_format,
        columns=list(report.columns),
        record_count=report.record_count,
        expires_in_seconds=TEMPORARY_RESULT_SECONDS,
    )
    count = report.record_count
    return (
        f"step {step}",
        exported,
        None if count is None else count_noun(count, "record"),
    )


async def export_result(
    ctx: RunContext[LeadDeps],
    wdk_step_id: int | None = None,
    gene_set_id: str | None = None,
    output_format: ReportFormat = "csv",
    columns: list[str] | None = None,
) -> ToolReturn[ExportedFile]:
    """Make a file of a strategy step's records or of a saved gene set's ids.

    A step is exported through the site's own tabular report, so the file is
    the one the site's download gives. The file shows in the conversation as a
    download where this call ran; the reply need not repeat its link.

    Args:
        wdk_step_id: A built step of this conversation's strategy. Leave it and
            gene_set_id out for the strategy's result step.
        gene_set_id: A saved gene set, as list_gene_sets names it. Its file
            holds the gene ids alone.
        output_format: csv or tsv.
        columns: The step's columns the researcher asks for, by the site's
            names as list_record_columns lists them; never guess one. The record
            id comes first on its own. Leave it out for the columns the site
            shows for the step.
    """
    asked = columns or []
    if gene_set_id is not None and (wdk_step_id is not None or asked):
        msg = "A gene set's file holds its gene ids alone; name a step for columns."
        raise ModelRetry(msg)
    named, exported, counted = (
        await _step_file(ctx, wdk_step_id, output_format, asked)
        if gene_set_id is None
        else await _gene_set_file(ctx, gene_set_id, output_format)
    )
    return with_summary(
        exported,
        action=f"Exported {named} as {output_format.upper()}",
        result=counted,
        ctx=ctx,
        extra=[
            FileChunk(url=exported.download_url, media_type=MEDIA_TYPES[output_format])
        ],
    )


__all__ = ["export_result"]
