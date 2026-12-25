from __future__ import annotations

import asyncio
from dataclasses import replace
from typing import Annotated

from assistant_core.platform.types import JSONObject
from pydantic import Field, JsonValue, TypeAdapter
from pydantic_ai import RunContext, Tool
from pydantic_ai.messages import ToolReturn
from veupathdb_mcp.catalog import GetParameterOptionsResult

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.lead.dispatch_context import inner_context
from strategist.ai.tools.standalone import (
    _catalog_elsewhere,
    catalog,
    catalog_discovery,
)
from strategist.ai.tools.standalone._catalog_elsewhere import ExperimentRead
from strategist.ai.tools.standalone.catalog_discovery import SearchOverviewBatchResult
from strategist.ai.tools.standalone.record_reads import record_columns_block


async def search_for_searches(
    ctx: RunContext[LeadDeps],
    query: str,
    record_type: str,
    keywords: list[str] | None = None,
    category: str | None = None,
    limit: int = 20,
) -> ToolReturn[list[JSONObject]]:
    """Find the site's searches nearest a question, ranked. Read-only.

    Each result gives name, displayName, description, category and the record
    type it returns. ``relevance`` is relative to the best hit, so the top hit
    reads 1.0 however weak it is. ``semanticSimilarity`` is the cosine of the
    query against the search: read it to tell a match from the best of
    nothing. ``decisionProbability``, when present, is the probability a
    Decisions choice gave that search, and a high one names the search that
    states the question. When no search states the question closely, when
    nothing matched, or when the ranking is by keyword only, the first entry is
    a note that says which. A ``recordColumns`` entry lists the record columns
    nearest the question. An ``otherSites`` entry, when present, is last: the
    experiments other VEuPathDB sites hold, each labelled with its site.
    read_experiment reads one of them.

    Args:
        query: The question in descriptive words, such as 'gametocyte RNA-Seq
            differential expression'.
        record_type: One record type from the site catalog section above, such
            as 'transcript' or 'organism'.
        keywords: Exact identifiers to match against search names, such as a
            dataset name fragment or an organism code.
        category: One search subcategory of the site ontology.
        limit: The most results to return.
    """
    inner = inner_context(ctx)
    col_task = asyncio.create_task(record_columns_block(ctx.deps.site_id, query))
    try:
        found = await catalog.search_for_searches(
            inner, query, record_type, keywords, category, limit
        )
    except BaseException:
        col_task.cancel()
        await asyncio.gather(col_task, return_exceptions=True)
        raise
    block = await col_task
    ctx.deps.shown_experiments.update(inner.deps.agent_state.elsewhere)
    if block is None:
        return found
    rows = TypeAdapter(list[JSONObject]).validate_python(found.return_value)
    return replace(found, return_value=[*rows, block])


async def get_search_overview(
    ctx: RunContext[LeadDeps],
    search_names: Annotated[list[str], Field(min_length=1, max_length=8)],
    record_type: str | None = None,
) -> ToolReturn[SearchOverviewBatchResult]:
    """Read 1 to 8 searches in parallel: each search's description, required
    and optional parameters, and parameter dependencies. Read-only.

    Args:
        search_names: 1 to 8 search names (urlSegment), such as
            ``['GenesWithSignalPeptide', 'GenesByTMHMM']``.
        record_type: The searches' record type. Omit it: the site names it.
    """
    return await catalog_discovery.get_search_overview(
        inner_context(ctx), search_names, record_type
    )


async def get_parameter_options(
    ctx: RunContext[LeadDeps],
    search_name: str,
    parameter_id: str,
    record_type: str | None = None,
    context_values: dict[str, JsonValue] | None = None,
    query: str | list[str] | None = None,
) -> ToolReturn[GetParameterOptionsResult]:
    """Read the values one parameter of a search allows. Read-only.

    The answer is ``parameter_info`` with the vocabulary, or
    ``parameter_not_on_search`` with the parameter names the search holds, or
    ``parent_context_required`` with the parents whose values the vocabulary
    needs. A dependent parameter's vocabulary follows its parents' values.

    Args:
        search_name: The search name (urlSegment).
        parameter_id: One parameter name get_search_overview gives for this
            search, copied exactly.
        record_type: The search's record type. Omit it: the site names it.
        context_values: The values of the parents this parameter depends on,
            each in the shape its ``statedSchema`` gives, such as
            ``{"profileset_generic": "<term>"}``. On a filter parameter, you
            may also include candidate clauses for ``parameter_id`` itself to
            check how many records or samples they select together.
        query: One phrase, or a list of the names of one concept, that narrows
            the vocabulary, such as ["RNA binding", "RNA recognition", "KH"].
            Hyphen and space match alike, and a phrase also matches its words
            in any order. On a filter parameter, it also reads the range of up
            to three range facets it names and, with candidate clauses in
            ``context_values``, returns surviving categorical values and counts.
    """
    return await catalog_discovery.get_parameter_options(
        inner_context(ctx),
        search_name,
        parameter_id,
        record_type,
        context_values,
        query,
    )


async def read_experiment(
    ctx: RunContext[LeadDeps], dataset_id: str
) -> ToolReturn[ExperimentRead]:
    """Read one experiment another VEuPathDB site holds. Read-only.

    The answer names the condition, the stage, the organism and the
    publications, and how its genes reach this site by orthology. Its searches
    run on its own site only. Its record URL and PMIDs are sources a reply may
    cite.

    Args:
        dataset_id: The dataset id of one experiment in the otherSites entry
            of a search_for_searches answer of this turn.
    """
    inner = inner_context(ctx)
    inner.deps.agent_state.elsewhere.update(ctx.deps.shown_experiments)
    return await _catalog_elsewhere.read_experiment(inner, dataset_id)


def catalog_reads() -> list[Tool[LeadDeps]]:
    return [
        Tool(search_for_searches),
        Tool(get_search_overview),
        Tool(get_parameter_options),
        Tool(read_experiment),
    ]
