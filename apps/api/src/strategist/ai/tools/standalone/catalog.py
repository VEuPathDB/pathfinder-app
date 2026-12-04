"""Agent tools for catalog discovery: record types, searches, categories,
transforms, phyletic codes and example public strategies."""

from collections.abc import Sequence
from typing import Literal, cast

from assistant_core.graph.stream_events import ToolSummaryStatus
from assistant_core.graph.tool_summary import with_summary
from assistant_core.platform.logging import get_logger
from assistant_core.platform.pydantic_base import CamelModel
from assistant_core.platform.types import JSONObject
from pydantic import ConfigDict, model_validator
from pydantic_ai import RunContext
from pydantic_ai.messages import ToolReturn
from veupathdb.wdk import get_site
from veupathdb_mcp import ToolErrorPayload, catalog, tool_payloads
from veupathdb_mcp.catalog import (
    SearchMatch,
    SearchNarrowing,
    VagueSearchQueryError,
    universal_searches,
)
from veupathdb_mcp.tool_payloads import SearchListing

from strategist.ai.agents.state import CatalogHit, CatalogRead
from strategist.ai.graph.runtime import AgentDeps
from strategist.ai.tools.standalone._catalog_elsewhere import (
    own_search_names,
    rank_other_sites,
    with_other_sites,
)
from strategist.domain.strategy.strategy_check import UnavailableCriterion
from strategist.domain.unread import Unread
from strategist.services.strategies.record_classes import (
    ListedTransform,
    plan_classes,
    search_record_types,
    transforms_accepting,
)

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


async def get_record_types(
    ctx: RunContext[AgentDeps],
) -> ToolReturn[list[dict[str, str]]]:
    """List available record types for this site."""
    record_types = await catalog.get_record_types(ctx.deps.site_id)
    return with_summary(
        [
            {
                "name": rt.name,
                "displayName": rt.display_name,
                "description": rt.description,
            }
            for rt in record_types
        ],
        f"{len(record_types)} record types",
        ctx=ctx,
    )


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
        record_type: The record type whose searches are ranked, one that
            get_record_types names for this site.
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
            f"The query {query} is too vague to rank searches",
            ctx=ctx,
            status="warn",
        )
    closeness = _closeness(matches, query)
    note = _ranking_note(closeness, ctx.deps.site_id, query)
    if criterion is not None and closeness in ("none", "faint"):
        ctx.deps.agent_state.unavailable_criteria.append(
            UnavailableCriterion(criterion=criterion, query=query, reason="no_search")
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
    summary = f"{found} searches on {get_site(ctx.deps.site_id).name}"
    match elsewhere:
        case Unread(reason=reason):
            summary += f"; other sites not read: {reason}"
            status: ToolSummaryStatus = "warn"
        case ranked:
            shown = state.record_elsewhere(
                (match.card for match in ranked),
                await own_search_names(ctx.deps.site_id) if ranked else frozenset(),
            )
            others = len({entry.site_id for entry in shown})
            if others:
                sites = "site" if others == 1 else "sites"
                summary += (
                    f"; related experiments on {others} other {sites} (for reference)"
                )
            status = "ok" if found else "empty"
    return with_summary(results, summary, ctx=ctx, status=status)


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


async def browse_search_categories(
    ctx: RunContext[AgentDeps],
    record_type: str,
) -> ToolReturn[list[JSONObject]]:
    """Browse available search categories and their example searches.

    Call this BEFORE search_for_searches to see what categories and search
    names exist on this site.  Returns categories grouped by the site's
    ontology, each with a count and up to 5 example display names.
    Use the category key as the 'category' parameter in search_for_searches.
    Use the example display names to formulate better search queries.

    Args:
        ctx: Agent run context.
        record_type: The record type whose categories are listed, one that
            get_record_types names for this site.
    """
    categories = await tool_payloads.list_search_categories(
        ctx.deps.site_id, record_type
    )
    return with_summary(
        [category.model_dump(by_alias=True) for category in categories],
        f"{len(categories)} categories",
        ctx=ctx,
    )


def record_a_listing(
    ctx: RunContext[AgentDeps], record_type: str, listed: Sequence[SearchListing]
) -> None:
    """Record a listing the model was shown, in its order and with no scores."""
    ctx.deps.record_catalog_read(
        CatalogRead(
            tool_call_id=ctx.tool_call_id or "",
            tool="list_searches",
            record_type=record_type,
            hits=[
                CatalogHit.model_validate(
                    listing.model_dump() | {"record_type": record_type}
                )
                for listing in listed
            ],
        )
    )


def record_transforms(
    ctx: RunContext[AgentDeps],
    classes: frozenset[str] | None,
    listed: Sequence[ListedTransform],
) -> None:
    ctx.deps.record_catalog_read(
        CatalogRead(
            tool_call_id=ctx.tool_call_id or "",
            tool="list_transforms",
            record_type="",
            accepting=classes,
            hits=[
                CatalogHit.model_validate(listing.model_dump()) for listing in listed
            ],
        )
    )


async def list_searches(
    ctx: RunContext[AgentDeps],
    record_type: str,
) -> ToolReturn[list[str]]:
    """List the search names of a record type, and nothing else.

    A site publishes thousands of searches, so the listing carries names only
    and stays inside one agent's history. Use search_for_searches for the
    display name, the description and the ranking.

    Args:
        ctx: Agent run context.
        record_type: The record type whose searches are listed, one that
            get_record_types names for this site.
    """
    listings = await tool_payloads.list_search_listings(ctx.deps.site_id, record_type)
    shown = [listing for listing in listings if listing.name]
    record_a_listing(ctx, record_type, shown)
    names = [listing.name for listing in shown]
    return with_summary(
        names,
        f"{len(names)} searches on {record_type}",
        ctx=ctx,
    )


async def list_transforms(
    ctx: RunContext[AgentDeps],
) -> ToolReturn[list[JSONObject]]:
    """List the transform and combine operations that run on the plan's steps.

    Returns the searches that chain onto a previous step's results, such as
    ortholog transforms, weight filters and span logic, across every record
    type of the site, each with the record type it is listed under. With a
    bound criterion it lists the ones whose input step may hold the record
    type of a bound criterion; with none bound it lists every one.

    Args:
        ctx: Agent run context.
    """
    classes = plan_classes(ctx.deps.agent_state.operational_spec_draft)
    transforms = await transforms_accepting(ctx.deps.site_id, classes)
    record_transforms(ctx, classes, transforms)
    taking = ", ".join(sorted(classes)) if classes else "any record type"
    return with_summary(
        [transform.model_dump(by_alias=True) for transform in transforms],
        f"{len(transforms)} transforms that take {taking}",
        ctx=ctx,
    )


async def lookup_phyletic_codes(
    ctx: RunContext[AgentDeps],
    query: str,
) -> ToolReturn[JSONObject | ToolErrorPayload]:
    """Look up phyletic genome and clade codes by name.

    On a genomics site the codes are for GenesByOrthologPattern: put a code or
    its label in included_species or excluded_species, one string with the
    codes separated by commas; profile_pattern is derived from those two
    parameters and is never written by hand. Its tree is read
    under the record type the site lists that search under. On OrthoMCL the
    codes are for phyletic_expression: each match carries its code, label,
    leaf and genomes, the number of genomes under a clade, and species groups
    the matched genomes by species, so the strains of one species are several
    genomes.

    Args:
        ctx: Agent run context.
        query: Species or clade name to search for (e.g., 'falciparum', 'human',
            'Apicomplexa'). A code with leaf=false is a clade and selects every
            genome under it.
    """
    listed = await search_record_types(ctx.deps.site_id, [ORTHOLOG_PATTERN_SEARCH])
    codes = await catalog.lookup_phyletic_codes(
        ctx.deps.site_id, listed.get(ORTHOLOG_PATTERN_SEARCH, ""), query
    )
    return with_summary(
        codes,
        f"{_PhyleticLookup.model_validate(codes).total} phyletic codes for {query}",
        ctx=ctx,
    )


async def search_example_plans(
    ctx: RunContext[AgentDeps],
    query: str,
    limit: int = 3,
) -> ToolReturn[list[JSONObject]]:
    """Retrieve relevant public strategies from WDK, ranked by semantic
    similarity to the query (falls back to lexical token overlap when the
    embedding API is unreachable).

    Args:
        ctx: Agent run context.
        query: User goal / query to match against public strategies.
        limit: Max number of results to return.
    """
    plans = await tool_payloads.rank_example_plans(ctx.deps.site_id, query, limit)
    return with_summary(plans, f"{len(plans)} example plans", ctx=ctx)
