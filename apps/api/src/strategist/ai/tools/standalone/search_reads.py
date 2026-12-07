"""Tools that read one catalog search without a step: how many genes it
returns, and which of a list of gene ids it holds."""

from __future__ import annotations

import re

from assistant_core.graph.tool_summary import count_noun, with_summary
from pydantic_ai import RunContext
from pydantic_ai.messages import ToolReturn
from veupathdb.wdk import get_site
from veupathdb_mcp import catalog
from veupathdb_mcp.catalog import SearchNarrowing, VagueSearchQueryError

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.lead.turn_facts import turn_facts
from strategist.ai.tools.standalone._variant_targets import (
    VariantResolver,
    build_variants,
    reject_combine_variants,
    resolved_variants,
)
from strategist.domain.gene_homes import TRANSCRIPT_RECORD_CLASS
from strategist.domain.membership_facts import MembershipFact
from strategist.domain.record_page import ListedRecord
from strategist.domain.refusal import Check, Problems, RefusalKey
from strategist.platform.refusals import ProblemsRefusal
from strategist.services.evidence.comparisons import (
    run_search_count,
    run_search_membership,
)
from strategist.services.experiment.search_reads import SearchCount, SearchMembership
from strategist.services.experiment.variant_comparison import (
    VariantInput,
    VariantSpec,
)
from strategist.services.record_pages import record_page_url
from strategist.services.strategies.record_classes import search_record_types

_LOOKUP_LIMIT = 5
_WORD_START = re.compile(r"(?<=[a-z])(?=[A-Z])")


async def unlisted_search(
    ctx: RunContext[LeadDeps], name: str, label: str, record_type: str | None
) -> ProblemsRefusal:
    """The refusal of a search the catalog does not list, with the searches
    the catalog lookup finds for its name."""
    site_id = ctx.deps.site_id
    query = _WORD_START.sub(" ", name)
    try:
        found = await catalog.search_for_searches(
            site_id,
            record_type,
            query,
            about=ctx.deps.resolving(),
            narrowing=SearchNarrowing(keywords=[name]),
            limit=_LOOKUP_LIMIT,
        )
    except VagueSearchQueryError:
        found = []
    unlisted = f"{site_id} lists no search {name} ({label})."
    key = RefusalKey(check=Check.UNLISTED_SEARCH, criterion=label, search=name)
    if not found:
        msg = (
            f"{unlisted} The catalog lookup for '{query}' finds no search, so "
            f"{site_id} has no search of that name."
        )
        return ProblemsRefusal(Problems.one(key, msg))
    named = ", ".join(f"{m.name} ({m.display_name})" for m in found)
    msg = (
        f"{unlisted} The catalog lookup for '{query}' finds: {named}. Call again "
        f"with one of these names. A search is absent from {site_id} only when "
        "this lookup finds none."
    )
    return ProblemsRefusal(Problems.one(key, msg))


async def _refuse_an_unlisted_search(
    ctx: RunContext[LeadDeps], search: VariantInput, record_type: str
) -> None:
    name = search.search_name
    if name in await search_record_types(ctx.deps.site_id, [name]):
        return
    raise await unlisted_search(ctx, name, search.label, record_type)


async def resolved_search(
    ctx: RunContext[LeadDeps],
    search: VariantInput,
    *,
    record_type: str,
    resolve: VariantResolver = resolved_variants,
) -> VariantSpec:
    """The search under the record type the catalog lists it under, with each
    value as the entry its vocabulary names. A name the catalog does not list is
    looked up among the searches of ``record_type``."""
    reject_combine_variants([search])
    await _refuse_an_unlisted_search(ctx, search, record_type)
    [spec] = await resolve(
        ctx.deps.runtime.strategy_session, [search], ctx.deps.resolving()
    )
    return spec


async def build_search(
    ctx: RunContext[LeadDeps], search: VariantInput, *, record_type: str
) -> VariantSpec:
    return await resolved_search(
        ctx, search, record_type=record_type, resolve=build_variants
    )


async def search_count_of(
    ctx: RunContext[LeadDeps], search: VariantInput
) -> SearchCount:
    spec = await build_search(ctx, search, record_type=TRANSCRIPT_RECORD_CLASS)
    return await run_search_count(ctx.deps.site_id, spec)


async def count_search(
    ctx: RunContext[LeadDeps], search: VariantInput
) -> ToolReturn[SearchCount]:
    """Count the genes one catalog search returns. Read-only.

    This answers "how many genes would this search find" for a search the
    strategy runs or not. The search runs as an anonymous WDK report, so no
    step is added and the strategy keeps its root and its count. The answer
    names the value of each parameter it ran as you state it; a pick left out runs at
    the site's default. The facts beside the reply show the count.

    A search name the catalog does not list is refused with the searches the
    catalog lookup finds for it. A search is absent only when that lookup
    finds none.

    Args:
        search: The search, its parameter values and a short ``label``.
    """
    counted = await search_count_of(ctx, search)
    ctx.deps.state.turn_markers.record_comparison(counted.fact())
    return with_summary(
        counted,
        action=f"Searched {get_site(ctx.deps.site_id).name}: {counted.label}",
        result=count_noun(counted.gene_count, "gene"),
        ctx=ctx,
    )


def _shown_record_ids(deps: LeadDeps) -> list[str]:
    """The records this turn's facts list, else those the conversation last showed."""
    facts = turn_facts(deps)
    return facts.record_ids() or [s.record_id for s in facts.shown_before]


async def genes_in_search(
    ctx: RunContext[LeadDeps],
    search: VariantInput,
    gene_ids: list[str] | None = None,
) -> ToolReturn[SearchMembership]:
    """Say which of a list of gene ids one catalog search holds. Read-only.

    This answers "which of these genes also have <property>": the search runs
    as an anonymous WDK report over its whole result, and no step is added.
    A gene record does not show every search's attribute, so a record read
    does not answer it. ``held`` and ``notHeld`` keep the asked order;
    ``unread`` holds ids past the capped read, which the search may hold.
    The facts beside the reply show which genes the search holds; a gene is
    named as ``[record:<id>]``.

    Args:
        search: The search, its parameter values and a short ``label``.
        gene_ids: The gene ids to check. Leave it out for the records this
            conversation showed last.
    """
    asked = list(dict.fromkeys(gene_ids or _shown_record_ids(ctx.deps)))
    if not asked:
        msg = (
            "No gene ids were given, and this conversation has shown no record. "
            "Name the gene ids to check."
        )
        raise ProblemsRefusal(
            Problems.one(RefusalKey(check=Check.GENE_IDS, criterion=search.label), msg)
        )
    spec = await build_search(ctx, search, record_type=TRANSCRIPT_RECORD_CLASS)
    site_id = ctx.deps.site_id
    membership = await run_search_membership(site_id, spec, asked)
    markers = ctx.deps.state.turn_markers
    markers.record_membership(
        MembershipFact(
            search_label=spec.label,
            records=[
                ListedRecord(
                    record_id=g, url=record_page_url(site_id, spec.record_type, g)
                )
                for g in asked
            ],
            held=membership.held,
            unread=membership.unread,
        )
    )
    return with_summary(
        membership,
        action=f"Checked which genes {spec.label} holds",
        result=f"{len(membership.held)} of {count_noun(len(asked), 'gene')} held",
        ctx=ctx,
    )
