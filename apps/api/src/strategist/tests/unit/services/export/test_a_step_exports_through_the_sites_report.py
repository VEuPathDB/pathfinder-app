from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

import httpx
import pytest
from veupathdb.auth_context import veupathdb_auth_token_ctx
from veupathdb.wdk import (
    StrategyAPI,
    TemporaryResultsAPI,
    VEuPathDBClient,
    get_site,
)
from veupathdb_mcp.records import UnknownNameError

from strategist.services.export import step_report
from strategist.services.export.step_report import StepReport, export_step_report

_STEP = 4401
_SEARCH = "GenesByText"


def _column(name: str, *, in_report: bool = True) -> dict[str, Any]:
    return {"name": name, "isInReport": in_report, "columnDataType": "STRING"}


_RECORD_TYPE = {
    "urlSegment": "transcript",
    "recordIdAttributeName": "primary_key",
    "attributes": [
        _column("primary_key"),
        _column("organism"),
        _column("gene_product"),
        _column("location_text"),
        _column("exon_count"),
        _column("overview", in_report=False),
    ],
}


@dataclass
class _Site:
    column_selection: list[str] | None = None
    created: list[dict[str, Any]] = field(default_factory=list)

    def answer(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path.removeprefix("/service")
        if path == f"/users/1/steps/{_STEP}":
            return httpx.Response(200, json=self._step())
        if path == "/record-types/transcript":
            return httpx.Response(200, json=_RECORD_TYPE)
        if path == f"/record-types/transcript/searches/{_SEARCH}":
            return httpx.Response(200, json=self._search())
        if path == "/temporary-results":
            self.created.append(json.loads(request.content))
            return httpx.Response(200, json={"id": "abc"})
        return httpx.Response(200, json={})

    def _step(self) -> dict[str, Any]:
        preferences = (
            {}
            if self.column_selection is None
            else {"columnSelection": self.column_selection}
        )
        return {
            "id": _STEP,
            "searchName": _SEARCH,
            "searchConfig": {"parameters": {}},
            "recordClassName": "transcript",
            "estimatedSize": 37,
            "displayPreferences": preferences,
        }

    def _search(self) -> dict[str, Any]:
        return {
            "searchData": {
                "urlSegment": _SEARCH,
                "defaultAttributes": ["primary_key", "organism", "gene_product"],
                "dynamicAttributes": [_column("wdk_weight")],
            },
            "validation": {"level": "NONE", "isValid": False},
        }


@pytest.fixture
def site(monkeypatch: pytest.MonkeyPatch) -> _Site:
    held = _Site()
    client = VEuPathDBClient(
        base_url="https://plasmodb.invalid/service",
        site_id="plasmodb",
        transport=httpx.MockTransport(held.answer),
    )
    veupathdb_auth_token_ctx.set("a-registered-token")
    monkeypatch.setattr(
        step_report, "get_strategy_api", lambda _: StrategyAPI(client, user_id="1")
    )
    monkeypatch.setattr(
        step_report,
        "get_results_api",
        lambda _: TemporaryResultsAPI(client, user_id="1"),
    )
    return held


def _url() -> str:
    return f"{get_site('plasmodb').service_url}/temporary-results/abc"


async def test_a_step_with_no_columns_asked_exports_the_searchs_default_columns(
    site: _Site,
) -> None:
    report = await export_step_report("plasmodb", _STEP, output_format="csv")

    assert site.created == [
        {
            "stepId": _STEP,
            "reportName": "attributesTabular",
            "reportConfig": {
                "attributes": ["primary_key", "organism", "gene_product"],
                "includeHeader": True,
                "attachmentType": "csv",
            },
        }
    ]
    assert report == StepReport(
        url=_url(),
        output_format="csv",
        columns=("primary_key", "organism", "gene_product"),
        record_count=37,
    )


async def test_asked_columns_follow_the_record_id_and_a_tsv_is_the_sites_text_file(
    site: _Site,
) -> None:
    report = await export_step_report(
        "plasmodb",
        _STEP,
        output_format="tsv",
        columns=["gene_product", "primary_key", "location_text"],
    )

    assert site.created[0]["reportConfig"] == {
        "attributes": ["primary_key", "gene_product", "location_text"],
        "includeHeader": True,
        "attachmentType": "text",
    }
    assert report.columns == ("primary_key", "gene_product", "location_text")


async def test_the_columns_the_step_shows_on_the_site_are_its_default(
    site: _Site,
) -> None:
    site.column_selection = ["primary_key", "exon_count"]

    report = await export_step_report("plasmodb", _STEP, output_format="csv")

    assert report.columns == ("primary_key", "exon_count")


async def test_a_column_the_sites_report_does_not_offer_is_refused_before_any_file(
    site: _Site,
) -> None:
    with pytest.raises(UnknownNameError, match="overview"):
        await export_step_report(
            "plasmodb", _STEP, output_format="csv", columns=["overview"]
        )

    assert site.created == []


async def test_a_column_the_search_adds_is_offered(site: _Site) -> None:
    report = await export_step_report(
        "plasmodb", _STEP, output_format="csv", columns=["wdk_weight"]
    )

    assert report.columns == ("primary_key", "wdk_weight")
