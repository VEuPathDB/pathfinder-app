from __future__ import annotations

from collections.abc import Sequence

from veupathdb.domain import SearchContext
from veupathdb.domain.parameters import WDKTreeBoxVocabNode
from veupathdb.errors import ValidationError
from veupathdb.wdk import WDKSearch, get_site, phyletic_tree_of
from veupathdb_mcp import catalog
from veupathdb_mcp.catalog import PHYLETIC_PROFILE_SEARCH, OrganismHolders

from strategist.domain.listed_names import joined
from strategist.domain.search_names import search_display_name
from strategist.platform.config import get_settings
from strategist.platform.library_refusals import FaultRow, library_rows
from strategist.services.site_routes import site_route_sentence
from strategist.services.strategies.record_classes import (
    search_record_types,
    takes_an_input_step,
)


def _names(site_ids: list[str]) -> str:
    return joined([get_site(site).name for site in site_ids])


def _elsewhere(site_id: str, held: OrganismHolders) -> OrganismHolders:
    return OrganismHolders(
        sites=[site for site in held.sites if site != site_id],
        unanswered=[site for site in held.unanswered if site != site_id],
    )


def _where(organism: str, held: OrganismHolders) -> str | None:
    if held.sites:
        unchecked = (
            f"; {_names(held.unanswered)} did not answer, so it was not checked"
            if held.unanswered
            else ""
        )
        return f"{organism} is on {_names(held.sites)}{unchecked}."
    if held.unanswered:
        return (
            f"Which site holds {organism} was not read: "
            f"{_names(held.unanswered)} did not answer."
        )
    return None


async def _profile_names(site_id: str, phrasings: Sequence[str]) -> str | None:
    listed = await search_record_types(site_id, [PHYLETIC_PROFILE_SEARCH])
    record_type = listed.get(PHYLETIC_PROFILE_SEARCH)
    if record_type is None:
        return None
    definition = await catalog.read_search_definition(
        site_id, record_type, PHYLETIC_PROFILE_SEARCH
    )
    tree = phyletic_tree_of(definition.parameters or [])
    if tree is None:
        return None
    named = [
        f"{name} ({codes[0]})"
        for name in phrasings
        if (codes := tree.resolve_terms([name]).codes)
    ]
    if not named:
        return None
    here = get_site(site_id).name
    return (
        f"{search_display_name(definition)} on {here} names {joined(named)}, so "
        f"{here} genes with or without orthologs in {'it' if len(named) == 1 else 'them'} "
        f"are found on {here}."
    )


async def organism_home(
    site_id: str, phrasings: Sequence[str], *, beside_this_site: bool
) -> str | None:
    if get_site(site_id).is_portal:
        return None
    held = await catalog.sites_holding_organisms(
        phrasings, budget_seconds=get_settings().site_preload_timeout_seconds
    )
    answers = {name: _elsewhere(site_id, answer) for name, answer in held.items()}
    said = [line for name, answer in answers.items() if (line := _where(name, answer))]
    holders = [site for answer in answers.values() for site in answer.sites]
    route = (
        [site_route_sentence(site_id, holders, 2 if beside_this_site else 1)]
        if holders
        else []
    )
    if not said and not route:
        return None
    profile = await _profile_names(site_id, phrasings)
    return " ".join([*([profile] if profile else []), *said, *route])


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
    match await organism_home(site_id, [term.value], beside_this_site=True):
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
