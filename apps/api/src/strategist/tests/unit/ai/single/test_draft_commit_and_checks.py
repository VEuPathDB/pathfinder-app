"""Unit tests for committing drafts, live get_strategy, and draft checks."""

from __future__ import annotations

from dataclasses import replace
from typing import Any
from unittest.mock import AsyncMock

import pytest
from pydantic_ai import ApprovalRequired, ModelRetry, RunContext
from pydantic_ai.messages import ToolReturn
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
    strategy,
    strategy_graph,
)
from strategist.ai.tools.standalone.diff_steps import diff_steps
from strategist.ai.tools.standalone.draft_tools import (
    CombineDraftsResult,
    combine_drafts,
    commit_strategy,
    probe_search,
)
from strategist.ai.tools.standalone.stated_typing import StatedStepNode
from strategist.ai.tools.standalone.strategy_graph import StrategySummaryResponse
from strategist.domain.strategy.draft import (
    DraftEntry,
    DraftFlag,
    DraftSampleRecord,
    DraftStepSummary,
    OrganismShare,
)
from strategist.domain.strategy.session import StrategyGraph, StrategySession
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


def _patch_simple_probe(
    monkeypatch: pytest.MonkeyPatch,
    responses: dict[str, ProbedSearch],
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
        del site_id, record_type, extra_columns
        return [_sample(gid, product=f"fetched {gid}") for gid in gene_ids]

    monkeypatch.setattr(draft_tools, "build_search", _build)
    monkeypatch.setattr(draft_tools, "run_probe_search", _probe)
    monkeypatch.setattr(_draft_helpers, "run_fetch_sample_details", _details)


def _probed(genes: list[str]) -> ProbedSearch:
    return ProbedSearch(
        total_count=len(genes),
        genome_percent=0.5,
        read_to_cap=False,
        sample_genes=[_sample(g) for g in genes[:1]],
        organisms=[
            OrganismShare(organism="Plasmodium falciparum 3D7", count=len(genes))
        ],
        record_keys=frozenset((g, "PlasmoDB") for g in genes),
        gene_ids=frozenset(genes),
        effective_params={"text_expression": "kinase"},
        flags=[],
    )


async def test_commit_strategy_asks_before_replacing_reconciles_drift_and_emits_chunks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    api = install_stub_api(monkeypatch)
    _patch_simple_probe(monkeypatch, {"Kinases": _probed(["G1", "G2"])})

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
    await probe_search(
        ctx, [VariantInput(label="Kinases", search_name="GenesByText", parameters={})]
    )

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


async def test_build_strategy_marks_draft_committed_and_inspect_skips_reemit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_simple_probe(
        monkeypatch,
        {
            "Kinases": _probed(["G1", "G2"]),
            "Secretory": _probed(["G2", "G3"]),
        },
    )
    ctx = lead_run_context()
    await probe_search(
        ctx,
        [
            VariantInput(label="Kinases", search_name="GenesByText", parameters={}),
            VariantInput(label="Secretory", search_name="GenesByText", parameters={}),
        ],
    )

    async def _fake_build(
        *args: object, **kwargs: object
    ) -> ToolReturn[dict[str, Any]]:
        del args, kwargs
        return ToolReturn(return_value={"ok": True, "wdkStrategyId": 42}, metadata=[])

    monkeypatch.setattr(strategy, "build_strategy", _fake_build)
    monkeypatch.setattr(
        "strategist.ai.single.replacing.get_stream_writer", lambda: lambda _c: None
    )

    out = await tools.build_strategy(
        ctx,
        root=StatedStepNode(search_name="GenesByText", parameters={}),
    )
    assert ctx.deps.drafts.committed is True
    [snap] = _chunks(out.metadata, "data-draft-snapshot")
    assert snap.data["committed"] is True

    inspected = await diff_steps(ctx, "d1", "d2")
    assert _chunks(inspected.metadata, "data-draft-snapshot") == []


async def test_commit_strategy_commits_dag_draft_reusing_leaves_across_branches(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    api = install_stub_api(monkeypatch)
    _patch_simple_probe(
        monkeypatch,
        {
            "Secreted": _probed(["G1", "G2", "G3"]),
            "Blood": _probed(["G1", "G2"]),
            "Gametocyte": _probed(["G2", "G3"]),
        },
    )
    monkeypatch.setattr(
        "strategist.services.strategies.tree_build.read_the_unread_kinds", AsyncMock()
    )
    monkeypatch.setattr(
        "strategist.ai.single.replacing.get_stream_writer", lambda: lambda _c: None
    )

    session = StrategySession(site_id="plasmodb")
    graph = StrategyGraph(graph_id="g1", name="Vaccine", site_id="plasmodb")
    graph.record_type = "transcript"
    session.graph = graph

    ctx = lead_run_context(strategy_session=session)
    await probe_search(
        ctx,
        [
            VariantInput(label="Secreted", search_name="GenesByText", parameters={}),
            VariantInput(label="Blood", search_name="GenesByText", parameters={}),
            VariantInput(label="Gametocyte", search_name="GenesByText", parameters={}),
        ],
    )
    left = returned(
        await combine_drafts(ctx, ["d1", "d2"], CombineOp.INTERSECT, label="Left"),
        CombineDraftsResult,
    )
    right = returned(
        await combine_drafts(ctx, ["d1", "d3"], CombineOp.INTERSECT, label="Right"),
        CombineDraftsResult,
    )
    root = returned(
        await combine_drafts(
            ctx, [left.handle, right.handle], CombineOp.UNION, label="Pool"
        ),
        CombineDraftsResult,
    )

    out = await commit_strategy(ctx, root.handle, description="Candidate pool")
    assert isinstance(out.return_value, dict)
    assert out.return_value["wdkStrategyId"] is not None
    assert ctx.deps.drafts.committed is True
    assert len(graph.steps) == 7
    assert "d1_copy_2" in graph.steps
    assert api.created_searches().count("GenesByText") == 4
    assert len(_chunks(out.metadata, "data-graph-snapshot")) == 1
    [snap] = _chunks(out.metadata, "data-draft-snapshot")
    assert snap.data["committed"] is True


async def test_commit_strategy_refuses_zero_added_union_before_calling_wdk(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    api = install_stub_api(monkeypatch)
    _patch_simple_probe(
        monkeypatch,
        {
            "Accessible": _probed(["G1", "G2", "G3"]),
            "Epitope": _probed(["G1", "G2"]),
            "Conserved": _probed(["G1"]),
        },
    )
    session = StrategySession(site_id="plasmodb")
    graph = StrategyGraph(graph_id="g1", name="Vaccine", site_id="plasmodb")
    graph.record_type = "transcript"
    session.graph = graph

    ctx = lead_run_context(strategy_session=session)
    await probe_search(
        ctx,
        [
            VariantInput(label="Accessible", search_name="GenesByText", parameters={}),
            VariantInput(label="Epitope", search_name="GenesByText", parameters={}),
            VariantInput(label="Conserved", search_name="GenesByText", parameters={}),
        ],
    )
    epitope_tier = returned(
        await combine_drafts(
            ctx, ["d1", "d2"], CombineOp.INTERSECT, label="Epitope tier"
        ),
        CombineDraftsResult,
    )
    strict_tier = returned(
        await combine_drafts(
            ctx,
            [epitope_tier.handle, "d3"],
            CombineOp.INTERSECT,
            label="Strict tier",
        ),
        CombineDraftsResult,
    )
    redundant_union = returned(
        await combine_drafts(
            ctx,
            [epitope_tier.handle, strict_tier.handle],
            CombineOp.UNION,
            label="Redundant union",
        ),
        CombineDraftsResult,
    )
    assert redundant_union.added_count == 0

    with pytest.raises(ModelRetry, match="adds 0 new records"):
        await commit_strategy(ctx, redundant_union.handle, description="Redundant")

    assert ctx.deps.drafts.committed is False
    assert api.created_searches() == []
