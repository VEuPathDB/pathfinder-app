from __future__ import annotations

from typing import Any
from uuid import uuid4

import pytest
from veupathdb.wdk import WDKStepTree

from strategist.domain.gene_preview import PREVIEW_ROWS, GenePreview, PreviewGene
from strategist.domain.strategy.session import StrategySession
from strategist.domain.unread import Unread
from strategist.services.search_waits import researcher_search_turn
from strategist.services.strategies import gene_preview
from strategist.services.strategies.sync_state import ensure_sync_state
from strategist.tests._support.holding_wdk import HoldingWDK, serve_the_holding_wdk
from strategist.tests.unit.ai.tools._strategy_edit_stubs import leaf, session_with

_ROOT = 9001
_REPORT = "POST /users/N/steps/N/reports/standard"
_URL = (
    "https://qa.plasmodb.org/plasmo.qa/app/workspace/strategies/42/9001/"
    "summary:_default"
)


class _Unheard:
    conversation_id = uuid4()
    turn_id = uuid4()

    async def write(self, chunk: dict[str, Any]) -> int:
        del chunk
        raise AssertionError


def _transcript(index: int) -> dict[str, Any]:
    gene = f"PF3D7_{index:07d}"
    return {
        "displayName": f"{gene}.1",
        "recordClassName": "TranscriptRecordClasses.TranscriptRecordClass",
        "id": [
            {"name": "source_id", "value": f"{gene}.1"},
            {"name": "gene_source_id", "value": gene},
            {"name": "project_id", "value": "PlasmoDB"},
        ],
        "attributes": {
            "gene_product": "erythrocyte membrane protein 1",
            "organism": "<i>Plasmodium falciparum 3D7</i>",
        },
        "tables": {},
        "tableErrors": [],
    }


def _session(*, root: int | None = _ROOT) -> StrategySession:
    session = session_with(leaf("a"), {"a": _ROOT})
    ensure_sync_state(session).wdk_step_tree = (
        None if root is None else WDKStepTree(step_id=root)
    )
    return session


@pytest.fixture
def site(monkeypatch: pytest.MonkeyPatch) -> HoldingWDK:
    wdk = HoldingWDK(records=[_transcript(i) for i in range(25)])
    serve_the_holding_wdk(monkeypatch, wdk)
    return wdk


async def test_a_preview_reads_the_first_ten_genes_once_in_a_turn(
    site: HoldingWDK,
) -> None:
    with researcher_search_turn(_Unheard()):
        preview = await gene_preview.read_gene_preview(_session())
        again = await gene_preview.read_gene_preview(_session())

    asked = site.written("POST", "/reports/standard")[0].body["reportConfig"]
    assert preview == again
    assert (site.sent[_REPORT], asked["attributes"], asked["pagination"]) == (
        1,
        ["gene_product", "organism"],
        {"offset": 0, "numRecords": PREVIEW_ROWS},
    )
    assert preview == GenePreview(
        url=_URL,
        genes=tuple(
            PreviewGene(
                record_id=f"PF3D7_{i:07d}",
                product="erythrocyte membrane protein 1",
                organism="Plasmodium falciparum 3D7",
            )
            for i in range(PREVIEW_ROWS)
        ),
    )


async def test_a_strategy_with_no_root_has_no_preview(site: HoldingWDK) -> None:
    assert await gene_preview.read_gene_preview(_session(root=None)) is None
    assert site.sent[_REPORT] == 0


async def test_a_report_the_site_does_not_answer_is_named(site: HoldingWDK) -> None:
    site.answers_before_refusing["step report"] = 0

    preview = await gene_preview.read_gene_preview(_session())

    assert preview == GenePreview(
        url=_URL,
        not_read=Unread(
            reason=(
                "HTTP 503: VEuPathDB service error: Request failed after retries: "
                "Service Unavailable"
            )
        ),
    )
