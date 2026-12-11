"""Unit tests for draft workspace tools, live get_strategy, and draft checks."""

from __future__ import annotations

from dataclasses import replace
from typing import Any
from unittest.mock import AsyncMock

import pytest
from pydantic_ai import ApprovalRequired, ModelRetry, RunContext
from pydantic_ai.ui.vercel_ai.response_types import DataChunk
from veupathdb.domain.parameters import MultiPickValue, StringValue
from veupathdb.domain.strategy import CombineOp, StrategyStepNode, flatten_tree
from veupathdb.wdk import WDKStrategyDetails

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.single import tools
from strategist.ai.single.check_strategy import strategy_check
from strategist.ai.tools.standalone import (
    _draft_helpers,
    draft_tools,
    strategy_graph,
)
from strategist.ai.tools.standalone.draft_tools import (
    CombineDraftsResult,
    InspectDraftResult,
    ProbeSearchResult,
    combine_drafts,
    commit_strategy,
    inspect_draft,
    probe_search,
)
from strategist.ai.tools.standalone.strategy_graph import StrategySummaryResponse
from strategist.domain.root_genes import RootGenes
from strategist.domain.strategy.draft import (
    DraftEntry,
    DraftFlag,
    DraftSampleRecord,
    DraftStepSummary,
    OrganismShare,
)
from strategist.domain.strategy.session import StrategyGraph, StrategySession
from strategist.domain.unread import Unread
from strategist.services.experiment.draft_probe import ProbedSearch
from strategist.services.experiment.variant_comparison import VariantInput, VariantSpec
from strategist.services.strategies.sync_state import WDKSyncState
from strategist.tests._support.run_context import lead_run_context
from strategist.tests._support.tool_returns import returned
from strategist.tests.unit.ai._strategy_judge import Judge, judged_context
from strategist.tests.unit.ai.tools._strategy_edit_stubs import install_stub_api


def _chunks(metadata: list[Any] | None, kind: str) -> list[DataChunk]:
    return [c for c in (metadata or []) if isinstance(c, DataChunk) and c.type == kind]


def _sample(gene_id: str, product: str = "kinase") -> DraftSampleRecord:
    return DraftSampleRecord(
        gene_id=gene_id,
        gene_name=f"NAME_{gene_id}",
        product=product,
        organism="Plasmodium falciparum 3D7",
    )


def _patch_probe(
    monkeypatch: pytest.MonkeyPatch,
    responses: dict[str, ProbedSearch],
    fetched: list[list[str]] | None = None,
) -> None:
    async def _build(
        ctx: RunContext[LeadDeps], search: VariantInput, *, record_type: str
    ) -> VariantSpec:
        del ctx
        return VariantSpec(
            label=search.label,
            search_name=search.search_name,
            parameters={"text_expression": StringValue(value=search.label)},
            record_type=record_type,
        )

    async def _probe(
        site_id: str,
        spec: VariantSpec,
        *,
        sample_limit: int = 12,
        extra_columns: tuple[str, ...] = (),
    ) -> ProbedSearch:
        del site_id, sample_limit, extra_columns
        return responses[spec.label]

    async def _details(
        site_id: str,
        record_type: str,
        gene_ids: list[str],
        *,
        extra_columns: tuple[str, ...] = (),
    ) -> list[DraftSampleRecord]:
        del site_id, record_type
        if fetched is not None:
            fetched.append(list(gene_ids))
        extra = {col: f"val_{col}" for col in extra_columns}
        return [
            DraftSampleRecord(
                gene_id=gid,
                product=f"fetched {gid}",
                organism="Plasmodium falciparum 3D7",
                extra=extra,
            )
            for gid in gene_ids
        ]

    monkeypatch.setattr(draft_tools, "build_search", _build)
    monkeypatch.setattr(draft_tools, "run_probe_search", _probe)
    monkeypatch.setattr(_draft_helpers, "run_fetch_sample_details", _details)


def _probed(
    genes: list[str],
    *,
    sample_genes: list[DraftSampleRecord] | None = None,
    read_to_cap: bool = False,
    total_count: int | None = None,
    flags: list[DraftFlag] | None = None,
) -> ProbedSearch:
    keys = frozenset((g, "PlasmoDB") for g in genes)
    return ProbedSearch(
        total_count=len(genes) if total_count is None else total_count,
        genome_percent=0.5,
        read_to_cap=read_to_cap,
        sample_genes=(
            [_sample(g) for g in genes[:1]] if sample_genes is None else sample_genes
        ),
        organisms=[
            OrganismShare(organism="Plasmodium falciparum 3D7", count=len(genes))
        ],
        record_keys=frozenset() if read_to_cap else keys,
        gene_ids=frozenset() if read_to_cap else frozenset(genes),
        effective_params={"text_expression": "kinase"},
        flags=flags or [],
    )


def _search_input(label: str) -> VariantInput:
    return VariantInput(label=label, search_name="GenesByText", parameters={})


async def test_probe_search_stores_draft_and_emits_snapshot(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_probe(monkeypatch, {"Kinases": _probed(["G1", "G2", "G3"])})
    ctx = lead_run_context()

    out = await probe_search(ctx, _search_input("Kinases"))
    result = returned(out, ProbeSearchResult)

    assert result.handle == "d1"
    assert result.total_count == 3
    assert result.genome_percent == 0.5
    assert [g.gene_id for g in result.sample_genes] == ["G1"]
    entry = ctx.deps.drafts.get("d1")
    assert entry is not None
    assert entry.ast.id == "d1"
    assert entry.gene_ids == frozenset({"G1", "G2", "G3"})
    [snap] = _chunks(out.metadata, "data-draft-snapshot")
    assert snap.data["activeHandle"] == "d1"
    assert snap.data["committed"] is False
    assert snap.data["steps"][0]["handle"] == "d1"


async def test_combine_drafts_evaluates_exact_sets_and_reuses_samples(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fetched: list[list[str]] = []
    _patch_probe(
        monkeypatch,
        {
            "Left": _probed(["G1", "G2", "G3"], sample_genes=[_sample("G1")]),
            "Right": _probed(["G2", "G3", "G4"], sample_genes=[_sample("G4")]),
        },
        fetched=fetched,
    )
    ctx = lead_run_context()
    await probe_search(ctx, _search_input("Left"))
    await probe_search(ctx, _search_input("Right"))

    out = await combine_drafts(ctx, "d1", "d2", CombineOp.INTERSECT)
    result = returned(out, CombineDraftsResult)

    counts = (
        result.handle,
        result.left_count,
        result.right_count,
        result.combined_count,
    )
    assert counts == ("d3", 3, 3, 2)
    assert result.kept_percent == pytest.approx(66.67, abs=0.01)
    assert fetched == [["G2", "G3"]]
    assert [g.gene_id for g in result.sample_genes] == ["G2", "G3"]
    entry = ctx.deps.drafts.get("d3")
    assert entry is not None
    assert entry.ast.operator == CombineOp.INTERSECT
    assert entry.ast.primary_input_id == "d1"
    assert entry.ast.secondary_input_id == "d2"
    [snap] = _chunks(out.metadata, "data-draft-snapshot")
    assert snap.data["activeHandle"] == "d3"


async def test_combine_drafts_rejects_missing_or_capped_handles(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_probe(
        monkeypatch,
        {
            "Small": _probed(["G1", "G2"]),
            "Huge": _probed([], read_to_cap=True, total_count=60_000),
        },
    )
    ctx = lead_run_context()
    await probe_search(ctx, _search_input("Small"))
    await probe_search(ctx, _search_input("Huge"))

    with pytest.raises(ModelRetry, match="d1, d2"):
        await combine_drafts(ctx, "d1", "d99", CombineOp.INTERSECT)

    with pytest.raises(ModelRetry, match="read cap"):
        await combine_drafts(ctx, "d1", "d2", CombineOp.INTERSECT)


async def test_combine_drafts_joins_current_strategy_and_rejects_over_cap(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_probe(monkeypatch, {"Right": _probed(["G2", "G3"])})
    session = StrategySession(site_id="plasmodb")
    graph = StrategyGraph(graph_id="g1", name="Existing", site_id="plasmodb")
    graph.record_type = "transcript"
    graph.steps = flatten_tree(
        StrategyStepNode(id="step_existing", search_name="GenesByTaxon")
    )
    graph.recompute_roots()
    session.graph = graph
    session.sync_state = WDKSyncState(
        wdk_step_ids={"step_existing": 100},
        step_counts={"step_existing": 2},
    )
    ctx = lead_run_context(strategy_session=session)
    await probe_search(ctx, _search_input("Right"))

    monkeypatch.setattr(
        _draft_helpers,
        "genes_of_the_strategy",
        AsyncMock(return_value=RootGenes(total=2, ids=("G1", "G2"))),
    )
    out = await combine_drafts(ctx, "current_strategy", "d1", CombineOp.INTERSECT)
    result = returned(out, CombineDraftsResult)

    assert (result.left_count, result.right_count, result.combined_count) == (2, 2, 1)
    entry = ctx.deps.drafts.get(result.handle)
    assert entry is not None
    assert entry.ast.primary_input_id == "step_existing"
    assert entry.ast.secondary_input_id == "d1"

    monkeypatch.setattr(
        _draft_helpers,
        "genes_of_the_strategy",
        AsyncMock(return_value=Unread(reason="too large")),
    )
    with pytest.raises(ModelRetry, match="apply_operations"):
        await combine_drafts(ctx, "current_strategy", "d1", CombineOp.INTERSECT)


async def test_inspect_draft_checks_anchors_and_handles_unread(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fetched: list[list[str]] = []
    _patch_probe(
        monkeypatch,
        {
            "Small": _probed(["G1", "G2"], sample_genes=[_sample("G1")]),
            "Huge": _probed(
                [], read_to_cap=True, total_count=60_000, sample_genes=[_sample("G9")]
            ),
        },
        fetched=fetched,
    )
    ctx = lead_run_context()
    await probe_search(ctx, _search_input("Small"))
    await probe_search(ctx, _search_input("Huge"))

    out_small = await inspect_draft(
        ctx,
        "d1",
        anchor_genes=["G1", "G99"],
        sample_limit=5,
        extra_columns=["go_terms"],
    )
    res_small = returned(out_small, InspectDraftResult)
    assert (res_small.held_anchors, res_small.not_held_anchors) == (["G1"], ["G99"])
    assert res_small.unread_anchors == []
    assert fetched == [["G1", "G2"]]
    assert res_small.sample_genes[0].extra == {"go_terms": "val_go_terms"}
    entry = ctx.deps.drafts.get("d1")
    assert entry is not None
    assert entry.summary.checked_anchors == {"G1": True, "G99": False}

    res_huge = returned(
        await inspect_draft(ctx, "d2", anchor_genes=["G1"]), InspectDraftResult
    )
    assert (res_huge.held_anchors, res_huge.not_held_anchors) == ([], [])
    assert res_huge.unread_anchors == ["G1"]


async def test_commit_strategy_asks_before_replacing_reconciles_drift_and_emits_chunks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    api = install_stub_api(monkeypatch)
    _patch_probe(monkeypatch, {"Kinases": _probed(["G1", "G2"])})

    async def _live_strategy(strategy_id: int) -> WDKStrategyDetails:
        step_id = next(iter(api.wdk.steps))
        return WDKStrategyDetails.model_validate(
            {
                "strategyId": strategy_id,
                "name": "Kinases",
                "rootStepId": step_id,
                "stepTree": {"stepId": step_id},
                "steps": {
                    str(step_id): {
                        "id": step_id,
                        "searchName": "GenesByText",
                        "searchConfig": {"parameters": {}},
                        "estimatedSize": 99,
                    }
                },
            }
        )

    monkeypatch.setattr(api, "get_strategy", _live_strategy)
    monkeypatch.setattr(
        "strategist.services.strategies.tree_build.read_the_unread_kinds", AsyncMock()
    )
    monkeypatch.setattr(
        "strategist.ai.single.replacing.get_stream_writer", lambda: lambda _c: None
    )

    session = StrategySession(site_id="plasmodb")
    graph = StrategyGraph(graph_id="g1", name="Test", site_id="plasmodb")
    graph.record_type = "transcript"
    session.graph = graph

    ctx = lead_run_context(strategy_session=session)
    await probe_search(ctx, _search_input("Kinases"))

    out = await commit_strategy(ctx, "d1", description="Kinase genes")
    assert isinstance(out.return_value, dict)
    assert out.return_value["reconciliation"]["matched"] is False
    assert out.return_value["reconciliation"]["diffs"] == {"d1": [2, 99]}
    assert ctx.deps.drafts.committed is True
    assert len(_chunks(out.metadata, "data-graph-snapshot")) == 1
    [snap] = _chunks(out.metadata, "data-draft-snapshot")
    assert snap.data["committed"] is True
    assert api.created_searches() == ["GenesByText"]

    with pytest.raises(ApprovalRequired):
        await commit_strategy(ctx, "d1")


async def test_get_strategy_live_reads_fresh_site_counts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session = StrategySession(site_id="plasmodb")
    graph = StrategyGraph(graph_id="g1", name="Test", site_id="plasmodb")
    graph.record_type = "transcript"
    graph.steps = flatten_tree(
        StrategyStepNode(
            id="s1",
            search_name="GenesByTaxon",
            parameters={"organism": MultiPickValue(values=["Pf3D7"])},
        )
    )
    graph.recompute_roots()
    session.graph = graph
    session.sync_state = WDKSyncState(
        wdk_step_ids={"s1": 100},
        step_counts={"s1": 10},
        wdk_strategy_id=500,
    )
    ctx = lead_run_context(strategy_session=session)
    monkeypatch.setattr(strategy_graph, "read_the_unread_kinds", AsyncMock())
    monkeypatch.setattr(
        strategy_graph, "read_wdk_step_counts", AsyncMock(return_value={"s1": 42})
    )

    cached = returned(
        await tools.get_strategy(ctx, summary_only=False, live=False),
        StrategySummaryResponse,
    )
    live = returned(
        await tools.get_strategy(ctx, summary_only=False, live=True),
        StrategySummaryResponse,
    )
    assert cached.steps is not None
    assert cached.steps[0].estimated_size == 10
    assert live.steps is not None
    assert live.steps[0].estimated_size == 42
    assert live.root_count == 42


async def test_check_strategy_surfaces_draft_flags_and_samples_to_judge() -> None:
    judge = Judge({"matches_the_request": True})
    ctx = judged_context(judge)
    flag = DraftFlag(
        kind="no_op_filter",
        severity="warn",
        message="Intersection kept 99.0% of the left step.",
    )
    ctx = replace(ctx)
    ctx.deps.drafts.add(
        DraftEntry(
            summary=DraftStepSummary(
                handle="d1",
                kind="leaf",
                label="Kinases",
                total_count=5,
                flags=[flag],
                sample_genes=[_sample("PF3D7_0100100", "protein kinase, putative")],
            ),
            ast=StrategyStepNode(id="d1", search_name="GenesByText"),
            record_keys=frozenset({("PF3D7_0100100", "PlasmoDB")}),
            gene_ids=frozenset({"PF3D7_0100100"}),
            samples_by_id={},
        )
    )

    await strategy_check(ctx, [], [], None)

    assert "no_op_filter" in judge.prompts[0]
    assert "protein kinase, putative" in judge.prompts[0]
