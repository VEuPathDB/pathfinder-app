from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

import pytest
from pydantic import JsonValue
from pydantic_ai.exceptions import ModelRetry
from veupathdb.domain.parameters import MultiPickValue, ParamValue, StringValue
from veupathdb_mcp.catalog import ResolveContext

from strategist.ai.single import rows
from strategist.services.strategies.sheet_params import SearchSheet
from strategist.tests._support.param_infos import sheet_of
from strategist.tests._support.recorded_searches import suite_search

_TAXON = suite_search("search_genes_by_taxon")


@dataclass
class RowCatalog:
    reads: list[tuple[str, dict[str, JsonValue]]] = field(default_factory=list)
    refused: set[str] = field(default_factory=set)


def _value(stated: JsonValue) -> ParamValue:
    match stated:
        case list():
            return MultiPickValue(values=[str(item) for item in stated])
        case _:
            return StringValue(value=str(stated))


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
        return {name: _value(value) for name, value in stated.items()}

    async def _sheet(site_id: str, search_name: str) -> SearchSheet | None:
        del site_id
        if search_name != _TAXON.url_segment:
            return None
        return SearchSheet(
            display_name=_TAXON.display_name,
            parameters=sheet_of(list(_TAXON.parameters or [])),
        )

    monkeypatch.setattr(rows, "typed_values", _typed)
    monkeypatch.setattr(rows, "search_sheet", _sheet)
    return catalog
