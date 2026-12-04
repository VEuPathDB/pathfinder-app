"""The gene set tools and the clear the agents share."""

from __future__ import annotations

from pydantic_ai import RunContext
from pydantic_ai.messages import ToolReturn

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.lead.dispatch_context import inner_context
from strategist.ai.tools.standalone import (
    conversation,
    export,
    gene_sets,
)
from strategist.ai.tools.standalone.conversation_models import ClearStrategyResult
from strategist.ai.tools.standalone.export_models import (
    ExportResultResponse,
    GeneSetFormat,
)
from strategist.ai.tools.standalone.gene_set_models import (
    GeneSetCreatedResponse,
    GeneSetListResponse,
    GeneSetName,
    PastedGeneIds,
)


async def save_gene_set(
    ctx: RunContext[LeadDeps],
    name: GeneSetName,
    step_id: str | None = None,
    gene_ids: PastedGeneIds | None = None,
) -> ToolReturn[GeneSetCreatedResponse]:
    """Save a gene set the user can export and publish.

    This is the save the user asks for when they say "save these genes as a
    gene set". The set appears in the conversation, and its id is what the export
    tools take. ``remember`` stores a note about a set; it creates none.
    Controls are saved with ``build_control_set``, never as a gene set.

    Args:
        name: The name the user gave the set.
        step_id: The step of THIS conversation's strategy whose genes to save,
            by its graph id (e.g. 'step_3'). Leave it out for the strategy's
            root step. The genes of a step are read from that step on
            VEuPathDB, and its WDK ids come from the strategy; never type one.
        gene_ids: A list of gene IDs the user pasted or this turn computed,
            which no step holds. It saves that list alone, so leave it out
            whenever the genes are a step's.
    """
    return await gene_sets.save_gene_set(
        inner_context(ctx),
        name=name,
        step_id=step_id,
        gene_ids=gene_ids,
    )


async def list_gene_sets(
    ctx: RunContext[LeadDeps],
) -> ToolReturn[GeneSetListResponse]:
    """List the gene sets the user saved on this site, each with its id.

    Call it before you use a gene-set id you did not just create, and when a
    tool answers that an id names nothing.
    """
    return await gene_sets.list_gene_sets(inner_context(ctx))


async def export_gene_set(
    ctx: RunContext[LeadDeps],
    gene_set_id: str,
    output_format: GeneSetFormat = "csv",
) -> ToolReturn[ExportResultResponse]:
    """Export a saved gene set as a downloadable CSV or TXT file.

    This is the download the user asks for when they name a set they saved.
    Take the id from ``list_gene_sets``. The reply carries
    the link, which expires after ten minutes, so give it to the user.

    Args:
        gene_set_id: The gene set to export.
        output_format: Export format: csv or txt.
    """
    return await export.export_gene_set(
        inner_context(ctx),
        gene_set_id=gene_set_id,
        output_format=output_format,
    )


async def clear_the_strategy(
    ctx: RunContext[LeadDeps],
) -> ToolReturn[ClearStrategyResult]:
    """Clear every step and set its request and control sets aside."""
    inner = inner_context(ctx)
    cleared = await conversation.clear_strategy(inner, confirm=True)
    state = ctx.deps.state
    state.turn_markers.edited = True
    state.domain.set_the_cleared_strategy_aside()
    return cleared
