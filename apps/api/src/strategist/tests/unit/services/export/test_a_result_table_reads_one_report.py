from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

import httpx
import pytest
from veupathdb.auth_context import veupathdb_auth_token_ctx
from veupathdb.wdk import StrategyAPI, VEuPathDBClient
from veupathdb_mcp.records import UnknownNameError

from strategist.services.export import step_report
from strategist.services.export.step_report import (
    CELL_CHARS,
    RESULT_ROWS_CAP,
    StepRows,
    read_step_rows,
)

_STEP = 4401
_SEARCH = "GenesByText"
_AMA1 = "PF3D7_1133400"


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


def _record(gene: str, product: str) -> dict[str, Any]:
    return {
        "displayName": gene,
        "id": [
            {"name": "gene_source_id", "value": gene},
            {"name": "source_id", "value": f"{gene}.1"},
            {"name": "project_id", "value": "PlasmoDB"},
        ],
        "attributes": {
            "primary_key": gene,
            "organism": "<i>Plasmodium falciparum 3D7</i>",
            "gene_product": product,
            "location_text": "Pf3D7_11_v3:1,293,543..1,295,668(+)",
        },
        "tables": {},
        "tableErrors": [],
    }


@dataclass
class _Site:
    total: int = 2
    product: str = "apical membrane antigen 1"
    reports: list[dict[str, Any]] = field(default_factory=list)

    def answer(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path.removeprefix("/service")
        if path == f"/users/1/steps/{_STEP}":
            return httpx.Response(200, json=self._step())
        if path == "/record-types/transcript":
            return httpx.Response(200, json=_RECORD_TYPE)
        if path == f"/record-types/transcript/searches/{_SEARCH}":
            return httpx.Response(200, json=self._search())
        if path == f"/users/1/steps/{_STEP}/reports/standard":
            self.reports.append(json.loads(request.content))
            return httpx.Response(200, json=self._answer())
        return httpx.Response(404, json={})

    def _step(self) -> dict[str, Any]:
        return {
            "id": _STEP,
            "searchName": _SEARCH,
            "searchConfig": {"parameters": {}},
            "recordClassName": "transcript",
            "estimatedSize": 3,
            "displayPreferences": {},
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

    def _answer(self) -> dict[str, Any]:
        return {
            "meta": {
                "displayViewTotalCount": self.total,
                "attributes": ["primary_key", "organism", "gene_product"],
            },
            "records": [
                _record(_AMA1, self.product),
                _record("PF3D7_0102200", "ring-infected erythrocyte surface antigen"),
            ],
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
    yield held
    veupathdb_auth_token_ctx.reset(reset)


async def test_the_table_reads_the_columns_the_site_shows_in_one_report(
    site: _Site,
) -> None:
    rows = await read_step_rows("plasmodb", _STEP)

    assert site.reports == [
        {
            "reportConfig": {
                "attributes": ["primary_key", "organism", "gene_product"],
                "pagination": {"offset": 0, "numRecords": RESULT_ROWS_CAP},
            },
            "viewFilters": [
                {"name": "representativeTranscriptOnly", "value": {}, "disabled": False}
            ],
        }
    ]
    assert rows == StepRows(
        wdk_step_id=_STEP,
        record_class="transcript",
        columns=("organism", "gene_product"),
        rows=[
            {
                "id": _AMA1,
                "organism": "Plasmodium falciparum 3D7",
                "gene_product": "apical membrane antigen 1",
            },
            {
                "id": "PF3D7_0102200",
                "organism": "Plasmodium falciparum 3D7",
                "gene_product": "ring-infected erythrocyte surface antigen",
            },
        ],
        gene_ids=[_AMA1, "PF3D7_0102200"],
        total=2,
    )
    assert rows.model_dump(by_alias=True)["complete"] is True


async def test_asked_columns_follow_the_record_id(site: _Site) -> None:
    await read_step_rows("plasmodb", _STEP, ["gene_product"])

    assert site.reports[0]["reportConfig"]["attributes"] == [
        "primary_key",
        "gene_product",
    ]


async def test_a_result_past_the_cap_states_its_total_and_is_not_complete(
    site: _Site,
) -> None:
    site.total = 280 + RESULT_ROWS_CAP

    rows = await read_step_rows("plasmodb", _STEP)

    sent = rows.model_dump(by_alias=True)
    assert (sent["total"], sent["complete"]) == (280 + RESULT_ROWS_CAP, False)


async def test_a_column_the_report_does_not_offer_is_refused_before_a_report(
    site: _Site,
) -> None:
    with pytest.raises(UnknownNameError, match="overview"):
        await read_step_rows("plasmodb", _STEP, ["overview"])

    assert site.reports == []


async def test_the_agent_reads_each_gene_once_under_one_id(site: _Site) -> None:
    sent = (await read_step_rows("plasmodb", _STEP)).model_dump(by_alias=True)

    assert (sent["columns"], "geneIds" in sent, sent["rows"][0]["id"]) == (
        ("organism", "gene_product"),
        False,
        _AMA1,
    )


async def test_a_long_cell_is_cut_and_says_where(site: _Site) -> None:
    site.product = "kinase-" * 100

    rows = await read_step_rows("plasmodb", _STEP, ["gene_product"])

    assert rows.rows[0]["gene_product"] == (
        f"{site.product[:CELL_CHARS]} [cut at {CELL_CHARS} of 700 characters]"
    )
    assert rows.rows[1]["gene_product"] == "ring-infected erythrocyte surface antigen"
