from __future__ import annotations

import pytest
from veupathdb.errors import ValidationError
from veupathdb.wdk import WDKSearch

from strategist.services.strategies import sheet_params
from strategist.services.strategies.sheet_params import search_sheet


async def test_a_search_no_record_type_lists_has_no_sheet_under_a_named_type(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    read: list[str] = []

    async def _listed(_site_id: str, _names: list[str]) -> dict[str, str]:
        return {}

    async def _definition(
        _site_id: str, _record_type: str, search_name: str
    ) -> WDKSearch:
        read.append(search_name)
        raise ValidationError(
            title="Search not found", detail=f"Search not found: {search_name}."
        )

    monkeypatch.setattr(sheet_params, "search_record_types", _listed)
    monkeypatch.setattr(sheet_params, "catalog_search_definition", _definition)

    sheet = await search_sheet("plasmodb", "ExportPred", {}, record_type="transcript")

    assert (sheet, read) == (None, [])
