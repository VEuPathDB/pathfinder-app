from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

import pytest
from pydantic_ai import RunContext
from pydantic_ai.exceptions import ModelRetry
from pydantic_ai.ui.vercel_ai.response_types import DataChunk
from veupathdb.wdk import WDKStepTree
from veupathdb_mcp.records import NameKind, UnknownNameError

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.tools.standalone import export
from strategist.ai.tools.standalone.export import export_result
from strategist.ai.tools.standalone.export_models import ExportedFile
from strategist.domain.result_line import TurnFile
from strategist.domain.strategy.session import StrategySession
from strategist.services.export.step_report import ReportPlan
from strategist.services.gene_sets.types import GeneSet
from strategist.services.strategies.sync_state import ensure_sync_state
from strategist.tests.unit.ai._single_turns import held_strategy, single_context

_SET_STEP = 777
_SET = GeneSet(
    id="gs1",
    name="kinases",
    site_id="toxodb",
    gene_ids=["TGME49_200010", "TGME49_200020"],
    source="paste",
)


@dataclass
class _Exports:
    plans: list[tuple[str, int, tuple[str, ...]]] = field(default_factory=list)
    frozen: list[str] = field(default_factory=list)
    refused: str | None = None

    async def plan(
        self, site_id: str, wdk_step_id: int, columns: Sequence[str] = ()
    ) -> ReportPlan:
        if self.refused is not None:
            raise UnknownNameError(
                NameKind.COLUMN, self.refused, ["gene_product"], "The report"
            )
        self.plans.append((site_id, wdk_step_id, tuple(columns)))
        return ReportPlan(
            wdk_step_id=wdk_step_id,
            record_class="transcript",
            columns=("primary_key", *(c for c in columns if c != "primary_key")),
            record_count=410,
        )

    async def step_of(self, gene_set: GeneSet) -> int:
        self.frozen.append(gene_set.id)
        return _SET_STEP


@pytest.fixture
def exports(monkeypatch: pytest.MonkeyPatch) -> _Exports:
    held = _Exports()
    monkeypatch.setattr(export, "plan_step_report", held.plan)
    monkeypatch.setattr(export, "gene_set_step", held.step_of)

    async def _gene_set(gene_set_id: str, *, user_id: object) -> GeneSet | None:
        del user_id
        return _SET if gene_set_id == _SET.id else None

    monkeypatch.setattr(export, "get_gene_set", _gene_set)
    return held


def _rooted() -> StrategySession:
    session = held_strategy()
    ensure_sync_state(session).wdk_step_tree = WDKStepTree(step_id=300)
    return session


def _thread(ctx: RunContext[LeadDeps]) -> str:
    return f"/strategist/api/v1/exports/conversations/{ctx.deps.state.conversation_id}"


def _files(ctx: RunContext[LeadDeps]) -> list[TurnFile]:
    return ctx.deps.turn_markers.take_files()


def _said(metadata: object) -> list[tuple[object, object]]:
    assert isinstance(metadata, list)
    return [
        (chunk.data["action"], chunk.data["result"])
        for chunk in metadata
        if isinstance(chunk, DataChunk) and chunk.type == "data-tool-summary"
    ]


async def test_a_step_file_links_to_a_route_that_makes_a_fresh_file(
    exports: _Exports,
) -> None:
    ctx = single_context(_rooted())

    answered = await export_result(
        ctx, wdk_step_id=100, output_format="tsv", columns=["gene_product"]
    )

    link = f"{_thread(ctx)}/result?format=tsv&step=100&columns=gene_product"
    assert exports.plans == [
        ("plasmodb", 100, ("gene_product",)),
        ("plasmodb", 100, ()),
    ]
    assert answered.return_value == ExportedFile(
        download_url=link,
        format="tsv",
        columns=["primary_key", "gene_product"],
        record_count=410,
    )
    assert _files(ctx) == [TurnFile(url=link, media_type="text/tab-separated-values")]
    assert _said(answered.metadata) == [("Exported GenesByTaxon as TSV", "410 genes")]


async def test_with_no_step_named_the_link_names_the_result_step_it_exported(
    exports: _Exports,
) -> None:
    ctx = single_context(_rooted())

    answered = await export_result(ctx)

    link = f"{_thread(ctx)}/result?format=csv&step=300"
    assert (exports.plans, _files(ctx)) == (
        [("plasmodb", 300, ())],
        [TurnFile(url=link, media_type="text/csv")],
    )
    assert _said(answered.metadata) == [("Exported the result as CSV", "410 genes")]


async def test_a_step_the_strategy_does_not_hold_is_sent_back(
    exports: _Exports,
) -> None:
    with pytest.raises(ModelRetry):
        await export_result(single_context(_rooted()), wdk_step_id=999)
    assert exports.plans == []


async def test_a_column_the_report_lacks_is_sent_back_with_the_sites_names(
    exports: _Exports,
) -> None:
    exports.refused = "gene_name"

    with pytest.raises(ModelRetry, match="no column 'gene_name'"):
        await export_result(single_context(_rooted()), columns=["gene_name"])


async def test_a_gene_set_exports_the_asked_columns_from_its_own_step(
    exports: _Exports,
) -> None:
    ctx = single_context(_rooted())
    answered = await export_result(
        ctx,
        gene_set_id="gs1",
        output_format="tsv",
        columns=["gene_product"],
    )

    link = "/strategist/api/v1/gene-sets/gs1/file?format=tsv&columns=gene_product"
    assert (exports.frozen, exports.plans) == (
        ["gs1"],
        [("toxodb", _SET_STEP, ("gene_product",))],
    )
    assert answered.return_value == ExportedFile(
        download_url=link,
        format="tsv",
        columns=["primary_key", "gene_product"],
        record_count=410,
    )
    assert _files(ctx) == [TurnFile(url=link, media_type="text/tab-separated-values")]
    assert _said(answered.metadata) == [
        ("Exported the gene set kinases as TSV", "410 genes")
    ]


@pytest.mark.parametrize(
    ("gene_set_id", "wdk_step_id"), [("gs1", 100), ("ghost", None)]
)
async def test_a_gene_set_export_names_one_set_the_researcher_holds(
    exports: _Exports, gene_set_id: str, wdk_step_id: int | None
) -> None:
    with pytest.raises(ModelRetry):
        await export_result(
            single_context(_rooted()),
            wdk_step_id=wdk_step_id,
            gene_set_id=gene_set_id,
        )
    assert (exports.plans, exports.frozen) == ([], [])


async def test_columns_the_site_shows_by_default_link_as_the_default_file(
    exports: _Exports,
) -> None:
    ctx = single_context(_rooted())

    await export_result(ctx, columns=[])
    await export_result(ctx, columns=["primary_key"])

    link = f"{_thread(ctx)}/result?format=csv&step=300"
    assert _files(ctx) == [TurnFile(url=link, media_type="text/csv")] * 2


async def test_an_export_names_its_file_only_through_the_turn(
    exports: _Exports,
) -> None:
    answered = await export_result(single_context(_rooted()))

    assert isinstance(answered.metadata, list)
    assert [chunk.type for chunk in answered.metadata] == ["data-tool-summary"]
