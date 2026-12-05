from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

import pytest
from pydantic_ai.exceptions import ModelRetry
from pydantic_ai.ui.vercel_ai.response_types import DataChunk, FileChunk
from veupathdb.wdk import WDKStepTree
from veupathdb_mcp.records import NameKind, UnknownNameError

from strategist.ai.tools.standalone import export
from strategist.ai.tools.standalone.export import export_result
from strategist.ai.tools.standalone.export_models import ExportedFile
from strategist.domain.strategy.session import StrategySession
from strategist.services.export.service import ExportResult
from strategist.services.export.step_report import ReportFormat, StepReport
from strategist.services.gene_sets.types import GeneSet
from strategist.services.strategies.sync_state import ensure_sync_state
from strategist.tests.unit.ai._single_turns import held_strategy, single_context

_URL = "https://qa.plasmodb.org/plasmo.qa/service/temporary-results/abc"
_SET = GeneSet(
    id="gs1",
    name="kinases",
    site_id="plasmodb",
    gene_ids=["PF3D7_0102200", "PF3D7_1133400"],
    source="paste",
)


@dataclass
class _Exports:
    steps: list[tuple[str, int, ReportFormat, tuple[str, ...]]] = field(
        default_factory=list
    )
    sets: list[tuple[str, ReportFormat]] = field(default_factory=list)
    refused: str | None = None

    async def step(
        self,
        site_id: str,
        wdk_step_id: int,
        *,
        output_format: ReportFormat,
        columns: Sequence[str] = (),
    ) -> StepReport:
        if self.refused is not None:
            raise UnknownNameError(
                NameKind.COLUMN, self.refused, ["gene_product"], "The report"
            )
        self.steps.append((site_id, wdk_step_id, output_format, tuple(columns)))
        return StepReport(
            url=_URL,
            output_format=output_format,
            columns=("primary_key", *columns),
            record_count=410,
        )


@pytest.fixture
def exports(monkeypatch: pytest.MonkeyPatch) -> _Exports:
    held = _Exports()
    monkeypatch.setattr(export, "export_step_report", held.step)

    async def _gene_set(gene_set_id: str, *, user_id: object) -> GeneSet | None:
        del user_id
        return _SET if gene_set_id == _SET.id else None

    class _Store:
        async def export_gene_set(
            self, gene_set: GeneSet, output_format: ReportFormat
        ) -> ExportResult:
            held.sets.append((gene_set.id, output_format))
            return ExportResult(
                export_id="e1",
                filename=f"kinases.{output_format}",
                content_type="text/csv",
                url="/strategist/api/v1/exports/e1",
                size_bytes=40,
                expires_in_seconds=600,
            )

    monkeypatch.setattr(export, "get_gene_set", _gene_set)
    monkeypatch.setattr(export, "get_export_service", _Store)
    return held


def _rooted() -> StrategySession:
    session = held_strategy()
    ensure_sync_state(session).wdk_step_tree = WDKStepTree(step_id=300)
    return session


def _files(metadata: object) -> list[FileChunk]:
    assert isinstance(metadata, list)
    return [chunk for chunk in metadata if isinstance(chunk, FileChunk)]


def _said(metadata: object) -> list[tuple[object, object]]:
    assert isinstance(metadata, list)
    return [
        (chunk.data["action"], chunk.data["result"])
        for chunk in metadata
        if isinstance(chunk, DataChunk) and chunk.type == "data-tool-summary"
    ]


async def test_a_step_exports_the_asked_columns_as_a_file_in_the_timeline(
    exports: _Exports,
) -> None:
    answered = await export_result(
        single_context(_rooted()),
        wdk_step_id=100,
        output_format="tsv",
        columns=["gene_product"],
    )

    assert exports.steps == [("plasmodb", 100, "tsv", ("gene_product",))]
    assert answered.return_value == ExportedFile(
        download_url=_URL,
        format="tsv",
        columns=["primary_key", "gene_product"],
        record_count=410,
        expires_in_seconds=3600,
    )
    assert _files(answered.metadata) == [
        FileChunk(url=_URL, media_type="text/tab-separated-values")
    ]
    assert _said(answered.metadata) == [("Exported step 100 as TSV", "410 records")]


async def test_with_no_step_named_the_result_step_is_exported(
    exports: _Exports,
) -> None:
    await export_result(single_context(_rooted()))

    assert exports.steps == [("plasmodb", 300, "csv", ())]


async def test_a_step_the_strategy_does_not_hold_is_sent_back(
    exports: _Exports,
) -> None:
    with pytest.raises(ModelRetry):
        await export_result(single_context(_rooted()), wdk_step_id=999)
    assert exports.steps == []


async def test_a_column_the_report_lacks_is_sent_back_with_the_sites_names(
    exports: _Exports,
) -> None:
    exports.refused = "gene_name"

    with pytest.raises(ModelRetry, match="no column 'gene_name'"):
        await export_result(single_context(_rooted()), columns=["gene_name"])


async def test_a_gene_set_exports_its_ids(exports: _Exports) -> None:
    answered = await export_result(
        single_context(_rooted()), gene_set_id="gs1", output_format="tsv"
    )

    assert exports.sets == [("gs1", "tsv")]
    assert answered.return_value == ExportedFile(
        download_url="/strategist/api/v1/exports/e1",
        format="tsv",
        columns=["gene_id"],
        record_count=2,
        expires_in_seconds=600,
    )
    assert _files(answered.metadata) == [
        FileChunk(
            url="/strategist/api/v1/exports/e1",
            media_type="text/tab-separated-values",
        )
    ]
    assert _said(answered.metadata) == [("Exported kinases as TSV", "2 genes")]


@pytest.mark.parametrize(
    ("gene_set_id", "wdk_step_id", "columns"),
    [("gs1", None, ["gene_product"]), ("gs1", 100, None), ("ghost", None, None)],
)
async def test_a_gene_set_export_holds_ids_alone(
    exports: _Exports,
    gene_set_id: str,
    wdk_step_id: int | None,
    columns: list[str] | None,
) -> None:
    with pytest.raises(ModelRetry):
        await export_result(
            single_context(_rooted()),
            wdk_step_id=wdk_step_id,
            gene_set_id=gene_set_id,
            columns=columns,
        )
    assert (exports.steps, exports.sets) == ([], [])
