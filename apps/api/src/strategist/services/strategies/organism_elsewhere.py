from __future__ import annotations

from veupathdb.domain import SearchContext
from veupathdb.domain.parameters import WDKTreeBoxVocabNode
from veupathdb.errors import ValidationError
from veupathdb.wdk import WDKSearch, get_site
from veupathdb_mcp import catalog

from strategist.domain.listed_names import joined
from strategist.domain.search_names import search_display_name
from strategist.domain.unread import Unread
from strategist.platform.config import get_settings
from strategist.platform.library_refusals import FaultRow, library_rows
from strategist.services.site_routes import site_route_sentence
from strategist.services.strategies.record_classes import (
    search_record_types,
    takes_an_input_step,
)


def _names(site_ids: list[str]) -> str:
    return joined([get_site(site).name for site in site_ids])


async def organism_home(
    site_id: str, organism: str, *, beside_this_site: bool
) -> str | Unread | None:
    if get_site(site_id).is_portal:
        return None
    held = await catalog.sites_holding_organism(
        organism, budget_seconds=get_settings().site_preload_timeout_seconds
    )
    others = [site for site in held.sites if site != site_id]
    unanswered = [site for site in held.unanswered if site != site_id]
    if not others:
        return (
            Unread(reason=f"{_names(unanswered)} did not answer")
            if unanswered
            else None
        )
    unchecked = (
        f"; {_names(unanswered)} did not answer, so it was not checked"
        if unanswered
        else ""
    )
    route = site_route_sentence(site_id, others, 2 if beside_this_site else 1)
    return f"{organism} is on {_names(others)}{unchecked}. {route}"


async def takes_this_sites_genes(site_id: str, search_name: str) -> bool:
    listed = await search_record_types(site_id, [search_name])
    if search_name not in listed:
        return False
    definition = await catalog.read_search_definition(
        site_id, listed[search_name], search_name
    )
    return takes_an_input_step(definition)


def tree_tops(definition: WDKSearch, param_name: str) -> list[str]:
    """The top entries of a parameter's vocabulary tree, in the sheet's order.

    WDK roots a tree at a node that is not an entry, so its children are the top.
    A flat vocabulary has no tree and answers none.
    """
    param = next((p for p in definition.parameters or [] if p.name == param_name), None)
    match None if param is None else param.vocabulary:
        case WDKTreeBoxVocabNode() as root:
            return [child.data.display for child in root.children]
        case _:
            return []


def transform_reach(definition: WDKSearch, param_name: str, site_id: str) -> str:
    return (
        f"{search_display_name(definition)} on {get_site(site_id).name} reaches "
        f"{joined(tree_tops(definition, param_name))}."
    )


def refused_term(refusal: ValidationError) -> FaultRow | None:
    return next((row for row in library_rows(refusal) if row.value), None)


async def elsewhere_route(
    site_id: str, definition: WDKSearch, term: FaultRow
) -> str | None:
    if not takes_an_input_step(definition) or not tree_tops(definition, term.param):
        return None
    match await organism_home(site_id, term.value, beside_this_site=True):
        case str() as sentence:
            return f"{transform_reach(definition, term.param, site_id)} {sentence}"
        case _:
            return None


async def refused_write_error(search: SearchContext, refusal: ValidationError) -> str:
    said = refusal.detail or refusal.title
    term = refused_term(refusal)
    if term is None:
        return said
    definition = await catalog.read_search_definition(
        search.site_id, search.record_type, search.search_name
    )
    route = await elsewhere_route(search.site_id, definition, term)
    return said if route is None else f"{said} {route}"
