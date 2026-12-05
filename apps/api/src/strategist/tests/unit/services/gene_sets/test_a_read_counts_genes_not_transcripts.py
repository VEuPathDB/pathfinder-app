from __future__ import annotations

from collections.abc import Sequence

import pytest
from veupathdb.wdk import (
    StrategyAPI,
    WDKAnswer,
    WDKFilterValue,
    WDKRecordInstance,
    WDKSearchConfig,
    WDKSortSpec,
    WDKStep,
)

from strategist.services.gene_sets import step_genes

_ROWS = [
    ("PF3D7_0100100.1", "PF3D7_0100100"),
    ("PF3D7_0100100.2", "PF3D7_0100100"),
    ("PF3D7_0100200.1", "PF3D7_0100200"),
    ("PF3D7_0100300.1", "PF3D7_0100300"),
    ("PF3D7_0100300.2", "PF3D7_0100300"),
]
_GENES = ["PF3D7_0100100", "PF3D7_0100200", "PF3D7_0100300"]


def _row(transcript_id: str, gene_id: str) -> dict[str, object]:
    return WDKRecordInstance.model_validate(
        {
            "displayName": transcript_id,
            "recordClassName": "TranscriptRecordClasses.TranscriptRecordClass",
            "id": [
                {"name": "source_id", "value": transcript_id},
                {"name": "gene_source_id", "value": gene_id},
            ],
        }
    ).model_dump(by_alias=True)


class _TranscriptRows(StrategyAPI):
    def __init__(self) -> None:
        self.asked: list[dict[str, int] | None] = []

    async def find_step(self, step_id: int, user_id: str | None = None) -> WDKStep:
        del user_id
        return WDKStep(
            id=step_id,
            search_name="GenesByText",
            search_config=WDKSearchConfig(),
            record_class_name="gene",
        )

    async def get_step_records(
        self,
        step_id: int,
        attributes: list[str] | None = None,
        tables: list[str] | None = None,
        pagination: dict[str, int] | None = None,
        sorting: list[WDKSortSpec] | None = None,
        *,
        view_filters: Sequence[WDKFilterValue] | None = None,
    ) -> WDKAnswer:
        del step_id, attributes, tables, sorting, view_filters
        self.asked.append(pagination)
        window = pagination or {"offset": 0, "numRecords": len(_ROWS)}
        page = _ROWS[window["offset"] : window["offset"] + window["numRecords"]]
        return WDKAnswer.model_validate(
            {
                "meta": {
                    "totalCount": len(_ROWS),
                    "displayTotalCount": len(_GENES),
                    "recordClassName": "transcript",
                },
                "records": [_row(*each) for each in page],
            }
        )


@pytest.fixture
def rows(monkeypatch: pytest.MonkeyPatch) -> _TranscriptRows:
    api = _TranscriptRows()
    monkeypatch.setattr(step_genes, "get_strategy_api", lambda _site_id: api)
    return api


async def test_a_result_with_more_transcripts_than_genes_lists_every_gene(
    rows: _TranscriptRows,
) -> None:
    read = await step_genes.first_step_gene_ids(
        "plasmodb", 441031123, limit=3, page_size=2
    )

    assert (read.gene_ids, read.total) == (_GENES, 3)
    assert [asked["offset"] for asked in rows.asked if asked is not None] == [0, 2]


async def test_the_limit_counts_genes_not_rows(rows: _TranscriptRows) -> None:
    read = await step_genes.first_step_gene_ids(
        "plasmodb", 441031123, limit=2, page_size=2
    )

    assert (read.gene_ids, read.total) == (_GENES[:2], 3)
