from __future__ import annotations

import pytest
from veupathdb.domain.parameters import MultiPickValue
from veupathdb.wdk import WDKParameter, WDKSearch
from veupathdb_mcp.catalog import ParamFetcher

from strategist.domain.unread import Unread
from strategist.services.strategies import sheet_params
from strategist.services.strategies.sheet_params import SearchSheet, search_sheet
from strategist.tests._support.param_infos import sheet_of
from strategist.tests._support.recorded_searches import client_search, suite_search

_SNPS = suite_search("search_genes_by_ngs_snps")
_UNDER_VIVAX = client_search("search_genes_by_ngs_snps_under_another_organism")
_VIVAX = "Plasmodium vivax P01"


def _read(sheet: SearchSheet | Unread | None) -> SearchSheet:
    match sheet:
        case SearchSheet():
            return sheet
        case _:
            pytest.fail(f"no sheet was read: {sheet}")


@pytest.fixture
def fetched(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, str]]:
    contexts: list[dict[str, str]] = []

    async def _definition(
        _site_id: str, _record_type: str, _search_name: str
    ) -> WDKSearch:
        return _SNPS.model_copy(update={"display_name": "SNPs by <i>isolate</i>"})

    def _fetch_at(_site_id: str, _record_type: str, _search: str) -> ParamFetcher:
        async def fetch_at(context: dict[str, str]) -> list[WDKParameter]:
            contexts.append(context)
            return list(_UNDER_VIVAX.parameters or [])

        return fetch_at

    monkeypatch.setattr(sheet_params, "catalog_search_definition", _definition)
    monkeypatch.setattr(sheet_params, "wdk_fetch_under_parents_at", _fetch_at)
    return contexts


async def test_a_sheet_reads_its_dependent_vocabularies_under_its_values(
    fetched: list[dict[str, str]],
) -> None:
    sheet = _read(
        await search_sheet(
            "plasmodb",
            _SNPS.url_segment,
            {"organismSinglePick": MultiPickValue(values=[_VIVAX])},
            record_type="transcript",
        )
    )
    under = {i.name: i for i in sheet_of(_UNDER_VIVAX.parameters or [])}
    read = {i.name: i for i in sheet.parameters}
    assert (
        [context["organismSinglePick"] for context in fetched],
        read["variation_sample_meta"].filter_fields,
    ) == ([f'["{_VIVAX}"]'], under["variation_sample_meta"].filter_fields)


async def test_a_sheet_names_its_search_in_plain_text(
    fetched: list[dict[str, str]],
) -> None:
    sheet = _read(
        await search_sheet("plasmodb", _SNPS.url_segment, {}, record_type="transcript")
    )
    assert (sheet.display_name, fetched) == ("SNPs by isolate", [])
