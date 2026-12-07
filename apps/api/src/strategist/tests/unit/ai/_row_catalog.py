from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

import pytest
from pydantic import JsonValue
from pydantic_ai.exceptions import ModelRetry
from veupathdb.domain.parameters import MultiPickValue, ParamValue, SinglePickValue
from veupathdb.wdk import WDKSearch
from veupathdb_mcp.catalog import ResolveContext

from strategist.ai.single import rows
from strategist.domain.unread import Unread
from strategist.services.eda import analysis_kinds
from strategist.services.strategies.sheet_params import SearchSheet
from strategist.tests._support.eda_subset_search_doubles import (
    PHENOTYPE_SUBSET_SEARCH,
    recorded_eda_definition,
)
from strategist.tests._support.param_infos import sheet_of
from strategist.tests._support.record_classes import list_searches_under
from strategist.tests._support.recorded_searches import suite_search

_SHEETS: dict[str, WDKSearch] = {
    search.url_segment: search
    for search in (
        suite_search("search_genes_by_taxon"),
        suite_search("search_genes_by_rnaseq_gomez_diaz_percentile"),
    )
}


@dataclass
class RowCatalog:
    reads: list[tuple[str, dict[str, JsonValue]]] = field(default_factory=list)
    refused: set[str] = field(default_factory=set)
    dropped: set[str] = field(default_factory=set)
    unread: set[str] = field(default_factory=set)
    unlisted: set[str] = field(default_factory=set)
    sheets: list[tuple[str, dict[str, ParamValue], str | None]] = field(
        default_factory=list
    )
    leaves: dict[str, list[str]] = field(default_factory=dict)

    def read(self, stated: JsonValue) -> ParamValue:
        match _value(stated):
            case MultiPickValue(values=terms):
                return MultiPickValue(
                    values=[leaf for t in terms for leaf in self.leaves.get(t, [t])]
                )
            case other:
                return other


def _value(stated: JsonValue) -> ParamValue:
    match stated:
        case list():
            return MultiPickValue(values=[str(item) for item in stated])
        case _:
            return SinglePickValue(value=str(stated))


def install_row_catalog(monkeypatch: pytest.MonkeyPatch) -> RowCatalog:
    catalog = RowCatalog()

    async def _typed(
        about: ResolveContext,
        search_name: str,
        stated: Mapping[str, JsonValue],
        *,
        record_type: str | None = None,
        bound: Mapping[str, ParamValue] | None = None,
    ) -> dict[str, ParamValue]:
        del about, record_type, bound
        catalog.reads.append((search_name, dict(stated)))
        if search_name in catalog.refused:
            msg = f"{search_name}: the site holds no such value"
            raise ModelRetry(msg)
        return {
            name: catalog.read(value)
            for name, value in stated.items()
            if name not in catalog.dropped
        }

    async def _sheet(
        site_id: str,
        search_name: str,
        values: Mapping[str, ParamValue],
        record_type: str | None = None,
    ) -> SearchSheet | Unread | None:
        del site_id
        catalog.sheets.append((search_name, dict(values), record_type))
        if search_name in catalog.unread:
            return Unread(reason=f"the sheet of {search_name} did not arrive")
        if search_name in catalog.unlisted:
            return None
        search = _SHEETS.get(search_name)
        return SearchSheet(
            display_name=search_name if search is None else search.display_name,
            parameters=[] if search is None else sheet_of(search.parameters or []),
            radio_pairs={},
        )

    async def _definition(
        site_id: str, record_type: str, search_name: str
    ) -> WDKSearch:
        if search_name == PHENOTYPE_SUBSET_SEARCH:
            return await recorded_eda_definition(site_id, record_type, search_name)
        return _SHEETS.get(search_name, WDKSearch(url_segment=search_name))

    list_searches_under(monkeypatch, "transcript", [PHENOTYPE_SUBSET_SEARCH])
    monkeypatch.setattr(analysis_kinds, "read_search_definition", _definition)
    monkeypatch.setattr(rows, "typed_values", _typed)
    monkeypatch.setattr(rows, "search_sheet", _sheet)
    return catalog
