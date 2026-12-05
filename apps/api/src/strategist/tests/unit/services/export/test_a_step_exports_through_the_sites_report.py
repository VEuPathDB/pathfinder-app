from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from typing import Any

import httpx
import pytest
from veupathdb.auth_context import veupathdb_auth_token_ctx
from veupathdb.errors import ValidationError
from veupathdb.wdk import (
    StrategyAPI,
    TemporaryResultsAPI,
    VEuPathDBClient,
)
from veupathdb_mcp.records import UnknownNameError

from strategist.services.export import step_report
from strategist.services.export.step_report import (
    ReportPlan,
    StepReport,
    export_step_report,
    gene_set_step,
    plan_step_report,
)
from strategist.services.gene_sets.types import GeneSet

_STEP = 4401
_KINASES = GeneSet(
    id="gs1",
    name="kinases",
    site_id="plasmodb",
    gene_ids=["PF3D7_0102200", "PF3D7_1133400"],
    source="paste",
)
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
def site(monkeypatch: pytest.MonkeyPatch) -> Iterator[_Site]:
    reset = veupathdb_auth_token_ctx.set("a-registered-token")
    held = _Site()
    client = VEuPathDBClient(
        base_url="https://plasmodb.invalid/service",
        site_id="plasmodb",
        transport=httpx.MockTransport(held.answer),
    )
    monkeypatch.setattr(
        step_report, "get_strategy_api", lambda _: StrategyAPI(client, user_id="1")
    )
    monkeypatch.setattr(
        step_report,
        "get_results_api",
        lambda _: TemporaryResultsAPI(client, user_id="1"),
    )
    yield held
    veupathdb_auth_token_ctx.reset(reset)


def _url() -> str:
    return "https://plasmodb.invalid/service/temporary-results/abc"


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
                "applyFilter": True,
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
        "applyFilter": True,
    }
    assert report.columns == ("primary_key", "gene_product", "location_text")


async def test_a_transcript_steps_file_holds_one_transcript_per_gene(
    site: _Site,
) -> None:
    await export_step_report("plasmodb", _STEP, output_format="csv")

    assert site.created[0]["reportConfig"]["applyFilter"] is True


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


async def test_a_plan_names_the_columns_and_the_count_and_makes_no_file(
    site: _Site,
) -> None:
    plan = await plan_step_report("plasmodb", _STEP, columns=["exon_count"])

    assert (plan, site.created) == (
        ReportPlan(
            wdk_step_id=_STEP,
            record_class="transcript",
            columns=("primary_key", "exon_count"),
            record_count=37,
        ),
        [],
    )


async def test_a_gene_set_is_reported_from_the_step_that_holds_exactly_its_genes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked: list[tuple[str, list[str]]] = []

    async def _frozen(site_id: str, gene_ids: list[str]) -> int:
        asked.append((site_id, gene_ids))
        return _STEP

    monkeypatch.setattr(step_report, "frozen_step_id", _frozen)

    step = await gene_set_step(_KINASES)

    assert (step, asked) == (
        _STEP,
        [("plasmodb", ["PF3D7_0102200", "PF3D7_1133400"])],
    )


async def test_a_gene_set_with_no_genes_has_no_step(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _frozen(site_id: str, gene_ids: list[str]) -> None:
        del site_id, gene_ids

    monkeypatch.setattr(step_report, "frozen_step_id", _frozen)

    with pytest.raises(ValidationError, match="holds no genes"):
        await gene_set_step(replace(_KINASES, gene_ids=[]))
