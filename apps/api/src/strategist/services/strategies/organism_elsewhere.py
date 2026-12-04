from __future__ import annotations

from pydantic import BaseModel, ConfigDict
from veupathdb.domain import SearchContext
from veupathdb.domain.parameters import WDKTreeBoxVocabNode
from veupathdb.errors import ValidationError
from veupathdb.wdk import WDKSearch
from veupathdb_mcp import catalog
from veupathdb_mcp.embeddings import SemanticIndexUnavailableError

from strategist.domain.listed_names import joined
from strategist.domain.search_names import search_display_name
from strategist.domain.unread import INDEX_DOWN, Unread
from strategist.platform.library_refusals import FaultRow, library_rows
from strategist.services.site_routes import portal_route_sentence
from strategist.services.strategies.record_classes import takes_an_input_step


class ElsewhereRoute(BaseModel):
    model_config = ConfigDict(frozen=True)

    param: str
    value: str
    sites: list[str]
    sentence: str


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


def _reach(definition: WDKSearch, param_name: str, site_id: str) -> str:
    return (
        f"{search_display_name(definition)} on {site_id} reaches "
        f"{joined(tree_tops(definition, param_name))}"
    )


def reach_sentence(
    definition: WDKSearch, param_name: str, site_id: str, organism: str
) -> str:
    """What the transform's organism tree reaches, and where a transform to the
    organism runs instead."""
    return (
        f"{_reach(definition, param_name, site_id)}; a transform to {organism} runs "
        "on the VEuPathDB portal, where one strategy holds both organisms."
    )


def refused_term(refusal: ValidationError) -> FaultRow | None:
    return next((row for row in library_rows(refusal) if row.value), None)


async def elsewhere_route(
    site_id: str, definition: WDKSearch, term: FaultRow
) -> ElsewhereRoute | Unread | None:
    if not takes_an_input_step(definition) or not tree_tops(definition, term.param):
        return None
    try:
        holders = await catalog.sites_holding_organism(term.value)
    except SemanticIndexUnavailableError:
        return INDEX_DOWN
    others = [held for held in holders if held != site_id]
    if not others:
        return None
    return ElsewhereRoute(
        param=term.param,
        value=term.value,
        sites=others,
        sentence=(
            f"{_reach(definition, term.param, site_id)}. "
            f"{portal_route_sentence(site_id)}"
        ),
    )


async def refused_write_error(search: SearchContext, refusal: ValidationError) -> str:
    said = refusal.detail or refusal.title
    term = refused_term(refusal)
    if term is None:
        return said
    definition = await catalog.read_search_definition(
        search.site_id, search.record_type, search.search_name
    )
    match await elsewhere_route(search.site_id, definition, term):
        case ElsewhereRoute(sentence=sentence):
            return f"{said} {sentence}"
        case _:
            return said
