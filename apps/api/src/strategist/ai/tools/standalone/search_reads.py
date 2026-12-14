"""Catalog search validation and lookup for searches run without creating a step."""

from __future__ import annotations

import re

from pydantic_ai import RunContext
from veupathdb_mcp import catalog
from veupathdb_mcp.catalog import SearchNarrowing, VagueSearchQueryError

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.tools.standalone._variant_targets import (
    VariantResolver,
    build_variants,
    reject_combine_variants,
    resolved_variants,
)
from strategist.domain.refusal import Check, Problems, RefusalKey
from strategist.platform.refusals import ProblemsRefusal
from strategist.services.experiment.published_names import published_names
from strategist.services.experiment.variant_comparison import (
    VariantInput,
    VariantSpec,
)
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
    published = await published_names(ctx.deps.site_id, record_type, search.search_name)
    if not published.label:
        return spec
    return spec.model_copy(update={"search_display_name": published.label})


async def build_search(
    ctx: RunContext[LeadDeps], search: VariantInput, *, record_type: str
) -> VariantSpec:
    return await resolved_search(
        ctx, search, record_type=record_type, resolve=build_variants
    )
