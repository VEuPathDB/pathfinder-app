"""Agent tools for catalog discovery: search lookup, phyletic codes, and public examples."""

from typing import Literal, cast

from assistant_core.graph.stream_events import ToolSummaryStatus
from assistant_core.graph.tool_summary import count_noun, with_summary
from assistant_core.platform.logging import get_logger
from assistant_core.platform.pydantic_base import CamelModel
from assistant_core.platform.types import JSONObject
from pydantic import ConfigDict, model_validator
from pydantic_ai import RunContext
from pydantic_ai.messages import ToolReturn
from veupathdb_mcp import ToolErrorPayload, catalog
from veupathdb_mcp.catalog import (
    SearchMatch,
    SearchNarrowing,
    VagueSearchQueryError,
    universal_searches,
)

from strategist.ai.agents.state import CatalogHit, CatalogRead
from strategist.ai.graph.runtime import AgentDeps
from strategist.ai.tools.standalone._catalog_elsewhere import (
    rank_other_sites,
    with_other_sites,
)
from strategist.domain.count_words import counted
from strategist.domain.unread import Unread
from strategist.services.strategies.record_classes import search_record_types

logger = get_logger(__name__)

ORTHOLOG_PATTERN_SEARCH = "GenesByOrthologPattern"

# Mirrors the tool server's _MIN_SEMANTIC_SIM (0.35) and moves with it. A result
# whose closest scored hit is under it says so; the number changes that
# sentence and never refuses a search.
_FAINT_MATCH = 0.35


class _PhyleticLookup(CamelModel):
    """How many codes a phyletic lookup matched."""

    model_config = ConfigDict(extra="ignore")

    total: int = 0

    @model_validator(mode="before")
    @classmethod
    def _mapping_only(cls, raw: object) -> object:
        """An error payload carries no matches, so it counts as none."""
        return raw if isinstance(raw, dict) else {}


async def search_for_searches(
    ctx: RunContext[AgentDeps],
    query: str,
    record_type: str,
    keywords: list[str] | None = None,
    category: str | None = None,
    limit: int = 20,
    *,
    criterion: str | None = None,
) -> ToolReturn[list[JSONObject]]:
    """Find WDK searches by description and/or keywords.

    Returns a ranked list with name, displayName, description, category and
    what the search returns. ``relevance`` is relative to the best hit, so the
    top hit reads 1.0 however weak it is. ``semanticSimilarity`` is the
    absolute cosine of the query against the search: read it to tell a match
    from the best of nothing. ``decisionProbability``, when present, is the
    probability a Decisions choice over the offered searches gave that search:
    a high one names the search that states the query. When no search states
    the query closely, when
    nothing matched, or when the ranking is by keyword only, the first entry
    is a note that says which. An ``otherSites`` entry, when present, is last:
    experiments on other VEuPathDB sites, each labelled with its site. None of
    them can be bound here; read_experiment reads one.

    Args:
        ctx: Agent run context.
        query: Descriptive natural language query about what you're looking for.
            Be as descriptive as possible for better results.
            Example: 'gametocyte RNA-Seq differential expression DESeq analysis'
        record_type: One record type from the site catalog section above (e.g.
            'transcript' or 'organism').
        keywords: Optional exact identifiers to match against search names (urlSegment).
            These get massive score boost. Extract from dataset names, search
            name fragments, or organism codes mentioned in the user's request.
            Example: ['Su_strand_specific', 'Percentile', 'pfal3D7']
        category: Filter to a specific search subcategory from the site ontology.
        limit: Max results to return.
        criterion: The researcher's words for the criterion this lookup looks
            for. When no search states it, the turn records it as a criterion
            this site has no search for.
    """
    search_action = (
        f"Searched catalog: {criterion.strip()}"
        if criterion and criterion.strip()
        else "Searched available searches"
    )
    try:
        matches = await catalog.search_for_searches(
            ctx.deps.site_id,
            record_type=record_type,
            query=query,
            about=ctx.deps.resolving(),
            narrowing=SearchNarrowing(keywords=keywords or [], category=category),
            limit=limit,
        )
    except VagueSearchQueryError as exc:
        return with_summary(
            [cast("JSONObject", exc.rejection.model_dump(exclude_none=True))],
            action=search_action,
            result="Too vague to rank searches",
            ctx=ctx,
            status="warn",
        )
    closeness = _closeness(matches, query)
    note = _ranking_note(closeness, ctx.deps.site_id, query)
    if criterion is not None and closeness != "unscored":
        ctx.deps.agent_state.unavailable_criteria.note(
            criterion, query, found=closeness == "close"
        )
    # The reader's number is what the query ranked, not the universal searches
    # every result list carries.
    found = len(matches)
    seen = {m.name for m in matches}
    universal = await universal_searches(ctx.deps.site_id, record_type)
    answered = [*matches, *(u for u in universal if u.name not in seen)]
    results: list[JSONObject] = cast(
        "list[JSONObject]", [m.to_dict() for m in answered]
    )
    ctx.deps.record_catalog_read(
        CatalogRead(
            tool_call_id=ctx.tool_call_id or "",
            tool="search_for_searches",
            query=query,
            record_type=record_type,
            hits=[
                CatalogHit(
                    name=m.name,
                    display_name=m.display_name,
                    description=m.description,
                    record_type=m.record_type,
                    similarity=m.semantic_similarity,
                )
                for m in answered
            ],
        )
    )
    if note is not None:
        results.insert(0, {"note": note})
    # Other sites' experiments follow the own-site answer and bind nothing.
    state = ctx.deps.agent_state
    elsewhere = await rank_other_sites(ctx, query)
    results = with_other_sites(results, elsewhere, state.elsewhere, ctx.deps.site_id)
    summary = counted(found, "search", "searches")
    match elsewhere:
        case Unread(reason=reason):
            summary += f"; other sites not read: {reason}"
            status: ToolSummaryStatus = "warn"
        case ranked:
            shown = state.record_elsewhere(match.card for match in ranked)
            others = len({entry.site_id for entry in shown})
            if others:
                sites = "site" if others == 1 else "sites"
                datasets = "dataset" if len(shown) == 1 else "datasets"
                summary += (
                    f"; {len(shown)} related {datasets} on {others} other {sites}"
                )
            status = "ok" if found else "empty"
    return with_summary(
        results,
        action=search_action,
        result=summary,
        ctx=ctx,
        status=status,
    )


type _Closeness = Literal["none", "unscored", "faint", "close"]


def _closeness(matches: list[SearchMatch], query: str) -> _Closeness:
    """How close the ranking came to the query.

    A hit the index did not score says nothing about closeness, so only the
    scored hits are measured against the floor.
    """
    scored = [
        m.semantic_similarity for m in matches if m.semantic_similarity is not None
    ]
    best = max(scored, default=None)
    logger.info(
        "Searches ranked",
        query=query,
        hits=len(matches),
        scored=len(scored),
        best_similarity=best,
    )
    if not matches:
        return "none"
    if best is None:
        return "unscored"
    if best < _FAINT_MATCH:
        return "faint"
    return "close"


def _ranking_note(closeness: _Closeness, site_id: str, query: str) -> str | None:
    """The sentence that states how close the ranking came, or None when close."""
    match closeness:
        case "none":
            return (
                f"No search on {site_id} matched '{query}'; only the searches every "
                f"site offers are listed."
            )
        case "unscored":
            return (
                "The semantic index scored none of these results; the ranking is by "
                "keyword only."
            )
        case "faint":
            return f"No search on {site_id} states '{query}' closely; the nearest are listed."
        case "close":
            return None


async def lookup_phyletic_codes(
    ctx: RunContext[AgentDeps],
    query: str = "",
    parent_code: str | None = None,
) -> ToolReturn[JSONObject | ToolErrorPayload]:
    """Look up phyletic genome and clade codes by name or browse a clade's children.

    On a genomics site the codes are for GenesByOrthologPattern: put a code or
    its label in included_species or excluded_species, one string with the
    codes separated by commas; its hint states what a clade in each parameter
    keeps. profile_pattern is derived from those two parameters and is never
    written by hand. Its tree is read under the record type the site lists that
    search under. On OrthoMCL the codes are for phyletic_expression: each match
    carries its code, label, leaf and genomes, the number of genomes under a
    clade, and species groups the matched genomes by species.

    Args:
        ctx: Agent run context.
        query: Species, common name (e.g. 'human', 'yeast', 'mosquitoes'), or
            clade name (e.g. 'falciparum', 'Apicomplexa'). Leave empty to list
            top-level clades.
        parent_code: Optional parent clade code to list its immediate children.
    """
    listed = await search_record_types(ctx.deps.site_id, [ORTHOLOG_PATTERN_SEARCH])
    record_type = listed.get(ORTHOLOG_PATTERN_SEARCH, "")
    codes = (
        await catalog.lookup_phyletic_codes(
            ctx.deps.site_id, record_type, query, parent_code=parent_code
        )
        if parent_code is not None
        else await catalog.lookup_phyletic_codes(ctx.deps.site_id, record_type, query)
    )
    if parent_code is not None:
        action = f"Browsed phyletic clade {parent_code}"
    elif not query.strip():
        action = "Browsed top-level phyletic clades"
    else:
        action = f"Looked up phyletic codes for {query}"
    return with_summary(
        codes,
        action=action,
        result=count_noun(_PhyleticLookup.model_validate(codes).total, "code"),
        ctx=ctx,
    )
