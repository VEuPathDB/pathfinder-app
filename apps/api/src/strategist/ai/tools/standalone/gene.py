"""Standalone gene record lookup tools for pydantic-ai migration."""

from assistant_core.graph.tool_summary import count_noun, with_summary
from pydantic_ai import RunContext
from pydantic_ai.messages import ToolReturn
from veupathdb.errors import VEuPathDBError, VEuPathDBErrorCode
from veupathdb_mcp import ToolErrorPayload, tool_error
from veupathdb_mcp.gene_lookup import (
    GeneSearchResult,
    lookup_genes_by_text,
)
from veupathdb_mcp.wdk import GeneExpressionSummary, get_gene_expression_summary

from strategist.ai.graph.runtime import AgentDeps


async def lookup_gene_records(
    ctx: RunContext[AgentDeps],
    query: str,
    organism: str | None = None,
    limit: int = 10,
) -> ToolReturn[GeneSearchResult]:
    """Look up gene records by name, symbol, or description using VEuPathDB site-search.

    Use this to resolve human-readable gene names (from literature or user input)
    to VEuPathDB gene IDs.

    ``implied_organism`` names an organism the query's words suggest when no
    ``organism`` is given: its genes rank first, and no gene is filtered out.

    Args:
        ctx: Agent run context.
        query: Free-text query to search for gene records -- gene name, symbol,
            locus tag, product description, or keyword (e.g. 'PfAP2-G',
            'gametocyte surface antigen', 'Pfs25').
        organism: Organism filter (e.g. 'Plasmodium falciparum 3D7').
            Omit to search across all organisms on the site.
        limit: Max results to return (default 10).
    """
    found = await lookup_genes_by_text(
        ctx.deps.site_id,
        query,
        organism=organism,
        limit=max(1, min(limit, 50)),
        about=ctx.deps.resolving(),
    )
    return with_summary(
        found,
        action=f"Looked up genes for {query}",
        result=count_noun(found.total_count, "gene"),
        ctx=ctx,
        status="ok" if found.total_count else "empty",
    )


async def get_ai_expression_summary(
    ctx: RunContext[AgentDeps],
    gene_id: str,
) -> ToolReturn[GeneExpressionSummary | ToolErrorPayload]:
    """Read the VEuPathDB site's own AI summary of one gene's expression data.

    The site generates and caches these summaries itself; this tool only reads
    what is already there. A gene the site has not summarized returns
    `unavailable_reason`, which is the answer to relay.

    Args:
        ctx: Agent run context.
        gene_id: A gene source id on this site, for example 'PF3D7_1133400'.
    """
    try:
        found = await get_gene_expression_summary(ctx.deps.site_id, gene_id)
    except (VEuPathDBError, OSError) as exc:
        return with_summary(
            tool_error(VEuPathDBErrorCode.WDK_ERROR, str(exc)),
            action=f"Read the expression summary of {gene_id}",
            result="The site did not answer",
            ctx=ctx,
            status="warn",
        )
    if found.summary is None:
        return with_summary(
            found,
            action=f"Read the expression summary of {found.gene_id}",
            result="No summary on the site",
            ctx=ctx,
            status="empty",
        )
    # The site states what its summary covers. The caveat goes before the
    # headline, which the summary line's length limit may cut.
    covers = " (part of the experiment set)" if found.based_on_incomplete_data else ""
    return with_summary(
        found,
        action=f"Read the expression summary of {found.gene_id}{covers}",
        result=found.summary.headline,
        ctx=ctx,
    )
