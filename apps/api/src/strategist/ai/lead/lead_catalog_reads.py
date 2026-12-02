"""The Lead's read-only reads of the site's catalog, worded for the Lead."""

from __future__ import annotations

from assistant_core.platform.types import JSONObject
from pydantic import JsonValue
from pydantic_ai import RunContext, Tool
from pydantic_ai.messages import ToolReturn
from veupathdb_mcp.catalog import GetParameterOptionsResult, SearchOverviewResult

from strategist.ai.lead.dispatch_context import inner_context
from strategist.ai.lead.sub_agent_tools import LeadDeps
from strategist.ai.tools.standalone import catalog, catalog_discovery


async def search_for_searches(
    ctx: RunContext[LeadDeps],
    query: str,
    record_type: str,
    keywords: list[str] | None = None,
    category: str | None = None,
    limit: int = 20,
) -> ToolReturn[list[JSONObject]]:
    """Find the site's searches nearest a question, ranked. Read-only; it adds
    no step.

    Use it to find the search for one side of a comparison or a count. Each
    result gives name, displayName, description and the record type it
    returns.
    ``semanticSimilarity`` is the cosine of the query against the search: read
    it to tell a match from the best of nothing. When no search states the
    question closely, the first entry is a note that says so. An ``otherSites``
    entry, when present, is last: experiments other VEuPathDB sites hold, none
    of which runs on this site.

    Args:
        query: The question in descriptive words, such as 'gametocyte
            RNA-Seq differential expression'.
        record_type: The record type whose searches are ranked, 'transcript'
            for genes.
        keywords: Exact identifiers to match against search names.
        category: One search subcategory of the site ontology.
        limit: The most results to return.
    """
    return await catalog.search_for_searches(
        inner_context(ctx), query, record_type, keywords, category, limit
    )


async def get_search_overview(
    ctx: RunContext[LeadDeps],
    search_name: str,
    record_type: str | None = None,
) -> ToolReturn[SearchOverviewResult]:
    """Read one search's parameters before you count it. Read-only.

    The answer gives the search's description, its required and optional
    parameters, and which parameters depend on others. A count_search or
    compare_search_variants call takes these parameter names.

    Args:
        search_name: The search name (urlSegment), such as 'GenesByText'.
        record_type: The search's record type. Omit it: the site names it.
    """
    return await catalog_discovery.get_search_overview(
        inner_context(ctx), search_name, record_type
    )


async def get_parameter_options(
    ctx: RunContext[LeadDeps],
    search_name: str,
    parameter_id: str,
    record_type: str | None = None,
    context_values: dict[str, JsonValue] | None = None,
    query: str | list[str] | None = None,
) -> ToolReturn[GetParameterOptionsResult]:
    """Read the entries one parameter of a search allows. Read-only.

    The site's vocabulary holds the entry a count takes, so read it here and
    never ask the researcher for a value the site lists. Pass an entry's value
    or its label to count_search or compare_search_variants. The answer is
    ``parameter_info`` with the vocabulary, ``parameter_not_on_search`` with
    the parameter names the search holds, or ``parent_context_required`` with
    the parents whose values the vocabulary needs.

    Args:
        search_name: The search name (urlSegment).
        parameter_id: One parameter name get_search_overview gives for this
            search, copied exactly.
        record_type: The search's record type. Omit it: the site names it.
        context_values: The values of the parents this parameter depends on,
            each in the shape its ``statedSchema`` gives.
        query: One phrase, or a list of the names of one concept, that narrows
            the vocabulary. Hyphen and space match alike, and a phrase also
            matches its words in any order.
    """
    return await catalog_discovery.get_parameter_options(
        inner_context(ctx),
        search_name,
        parameter_id,
        record_type,
        context_values,
        query,
    )


def catalog_reads() -> list[Tool[LeadDeps]]:
    return [
        Tool(search_for_searches),
        Tool(get_search_overview),
        Tool(get_parameter_options),
    ]
