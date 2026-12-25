"""The parameters each search's sheet shows on one site, and the dependent
vocabularies a step's own parent values answer."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Collection, Mapping, Sequence

from assistant_core.platform.logging import get_logger
from pydantic import BaseModel, ConfigDict
from veupathdb.domain import SearchContext
from veupathdb.domain.parameters import ParamValue, to_wire
from veupathdb.errors import VEuPathDBError
from veupathdb.wdk import WDKSearch
from veupathdb_mcp.catalog import (
    ParameterInfo,
    ParamFetcher,
    fetch_search_details,
    format_param_info_typed,
    organism_parameter_of,
    read_search_definition,
    wdk_fetch_under_parents_at,
)

from strategist.domain.search_names import search_display_name
from strategist.domain.strategy.operational_spec import BoundValue
from strategist.domain.strategy.step_naming import StepTitle, bound_title
from strategist.domain.strategy.value_binding import parents_moved
from strategist.domain.unread import Unread
from strategist.services.site_errors import site_words
from strategist.services.strategies.record_classes import search_record_types
from strategist.services.strategies.search_sheets import radio_halves

logger = get_logger(__name__)

_UNLISTED = Unread(reason="the site lists the search under no record type")


async def _listed_under(site_id: str, search_name: str) -> str | None:
    listed = await search_record_types(site_id, [search_name])
    if search_name not in listed:
        logger.warning(
            "the site lists no record type for the search", search_name=search_name
        )
        return None
    return listed[search_name]


type DefinitionRead = Callable[[str, str, str], Awaitable[WDKSearch]]


async def catalog_search_definition(
    site_id: str, record_type: str, search_name: str
) -> WDKSearch:
    """The published definition of the search, read through the catalog.

    The structural parameters and the search properties are both dropped from the
    sheet. The catalog's per-process cache holds site metadata and no user data.
    """
    response, _ = await fetch_search_details(
        SearchContext(site_id, record_type, search_name)
    )
    return response.search_data


type SheetReads = dict[str, list[ParameterInfo] | Unread]


_SHEET_CONCURRENCY = 4


async def _read_one_sheet(
    site_id: str,
    search_name: str,
    read: DefinitionRead,
    sem: asyncio.Semaphore,
) -> tuple[str, list[ParameterInfo] | Unread]:
    async with sem:
        try:
            listed_under = await _listed_under(site_id, search_name)
            if listed_under is None:
                return search_name, _UNLISTED
            definition = await read(site_id, listed_under, search_name)
        except (VEuPathDBError, OSError) as exc:
            logger.warning(
                "search sheet unreadable",
                search_name=search_name,
                error=str(exc),
            )
            return search_name, Unread(reason=site_words(exc))
        return search_name, await _sheet_of(site_id, definition)


async def _parameters_read(
    site_id: str, search_names: Collection[str], read: DefinitionRead
) -> SheetReads:
    unique = sorted(set(search_names))
    if not unique:
        return {}
    sem = asyncio.Semaphore(_SHEET_CONCURRENCY)
    pairs = await asyncio.gather(
        *(_read_one_sheet(site_id, name, read, sem) for name in unique)
    )
    return dict(pairs)


async def _sheet_of(site_id: str, definition: WDKSearch) -> list[ParameterInfo]:
    declarations = definition.parameters or []
    return format_param_info_typed(
        declarations, organism=await organism_parameter_of(site_id, declarations)
    )


class SearchSheet(BaseModel):
    model_config = ConfigDict(frozen=True)

    display_name: str
    parameters: list[ParameterInfo]
    radio_pairs: dict[str, str]

    @property
    def organism_param(self) -> str | None:
        return next(
            (info.name for info in self.parameters if info.organism_param), None
        )

    def step_title(self, bound: Mapping[str, BoundValue]) -> StepTitle:
        return bound_title(
            self.display_name,
            bound,
            radio_pairs=self.radio_pairs,
            organism_param=self.organism_param,
        )


async def search_sheet(
    site_id: str,
    search_name: str,
    values: Mapping[str, ParamValue],
    record_type: str | None = None,
) -> SearchSheet | Unread | None:
    listed = await _listed_under(site_id, search_name)
    if listed is None:
        return None
    listed_under = record_type or listed
    definition = await catalog_search_definition(site_id, listed_under, search_name)
    published = await _sheet_of(site_id, definition)
    under = await _sheet_under(
        site_id,
        search_name,
        published,
        values,
        [info.name for info in published],
        listed_under,
    )
    match under:
        case Unread():
            return under
        case _:
            return SearchSheet(
                display_name=search_display_name(definition),
                parameters=published if under is None else under,
                radio_pairs=radio_halves(definition),
            )


def unread_sheets(reads: SheetReads) -> dict[str, Unread]:
    """Why each sheet that was not read was not read."""
    unread: dict[str, Unread] = {}
    for name, sheet in reads.items():
        match sheet:
            case Unread():
                unread[name] = sheet
            case _:
                pass
    return unread


def read_sheets(reads: SheetReads) -> dict[str, list[ParameterInfo]]:
    """The sheets of the searches that were read."""
    sheets: dict[str, list[ParameterInfo]] = {}
    for name, sheet in reads.items():
        match sheet:
            case Unread():
                continue
            case read:
                sheets[name] = read
    return sheets


async def parameters_of_searches(
    *,
    site_id: str,
    search_names: Collection[str],
) -> SheetReads:
    """Every parameter of every search the catalog reads, each read under the
    record type the catalog lists it under, and why each other search was not
    read."""
    return await _parameters_read(site_id, search_names, read_search_definition)


async def catalog_parameters_of_searches(
    *,
    site_id: str,
    search_names: Collection[str],
) -> SheetReads:
    """Every parameter of every search from the cached site catalog."""
    return await _parameters_read(site_id, search_names, catalog_search_definition)


def _bindable(sheet: list[ParameterInfo] | Unread) -> list[ParameterInfo] | Unread:
    match sheet:
        case Unread():
            return sheet
        case infos:
            return [info for info in infos if info.bindable]


async def sheet_params_for_searches(
    *,
    site_id: str,
    search_names: Collection[str],
) -> SheetReads:
    """The bindable parameters of each search the catalog reads, and why each
    other search was not read."""
    read = await parameters_of_searches(site_id=site_id, search_names=search_names)
    return {name: _bindable(sheet) for name, sheet in read.items()}


def _with_vocabulary(info: ParameterInfo, read: ParameterInfo) -> ParameterInfo:
    """The published entry holding the vocabulary another read answers."""
    return info.model_copy(
        update={
            "allowed_values": read.allowed_values,
            "allowed_values_total": read.allowed_values_total,
            "allowed_values_tree": read.allowed_values_tree,
            "allowed_values_note": read.allowed_values_note,
            "prompt_values": read.prompt_values,
            "vocab_leaves": read.vocab_leaves,
            "filter_fields": read.filter_fields,
            "filter_leaves": read.filter_leaves,
        }
    )


async def vocabularies_under(
    fetch_at: ParamFetcher, infos: list[ParameterInfo], values: Mapping[str, ParamValue]
) -> list[ParameterInfo]:
    """The published sheet with each dependent vocabulary as the bound parents
    answer it. WDK answers each sent value as its parameter's initial value, so
    the read gives vocabularies and nothing else."""
    if not any(info.wire_parents for info in infos):
        return infos
    read = await fetch_at({name: to_wire(value) for name, value in values.items()})
    organism = next((info.name for info in infos if info.organism_param), None)
    answered = {
        info.name: info for info in format_param_info_typed(read, organism=organism)
    }
    return [
        _with_vocabulary(info, answered[info.name])
        if info.wire_parents and info.name in answered
        else info
        for info in infos
    ]


async def _sheet_under(
    site_id: str,
    search_name: str,
    sheet: Sequence[ParameterInfo],
    values: Mapping[str, ParamValue],
    names: Collection[str],
    record_type: str,
) -> list[ParameterInfo] | Unread | None:
    """The sheet with each dependent vocabulary of these names read under the
    values; None while their parents hold the published values; else why the
    site did not read it."""
    if not parents_moved(values, names, sheet):
        return None
    try:
        fetch_at = wdk_fetch_under_parents_at(site_id, record_type, search_name)
        return await vocabularies_under(fetch_at, list(sheet), values)
    except (VEuPathDBError, OSError) as exc:
        logger.warning(
            "step vocabulary unreadable", search_name=search_name, error=str(exc)
        )
        return Unread(
            reason=(
                "the vocabulary under the values it holds was not read: "
                f"{site_words(exc)}"
            )
        )
