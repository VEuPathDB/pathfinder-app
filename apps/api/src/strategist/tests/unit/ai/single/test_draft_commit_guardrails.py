"""Unit tests for commit_strategy structural guardrails."""

from __future__ import annotations

import pytest
from pydantic_ai import ModelRetry, RunContext
from veupathdb.domain.parameters import StringValue
from veupathdb.domain.strategy import CombineOp

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.tools.standalone import _draft_helpers, draft_tools
from strategist.ai.tools.standalone.draft_tools import (
    CombineDraftsResult,
    combine_drafts,
    commit_strategy,
    probe_search,
)
from strategist.domain.strategy.draft import DraftSampleRecord, OrganismShare
from strategist.domain.strategy.session import StrategyGraph, StrategySession
from strategist.services.experiment.draft_probe import ProbedSearch
from strategist.services.experiment.variant_comparison import VariantInput, VariantSpec
from strategist.tests._support.run_context import lead_run_context
from strategist.tests._support.tool_returns import returned
from strategist.tests.unit.ai.tools._strategy_edit_stubs import install_stub_api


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


async def test_commit_strategy_rejects_unfactored_cloned_subtrees(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    api = install_stub_api(monkeypatch)
    _patch_simple_probe(
        monkeypatch,
        {
            "S1": _probed(["G1", "G2", "G3", "G4"]),
            "S2": _probed(["G2", "G3", "G5"]),
            "S3": _probed(["G1", "G6"]),
            "StageA": _probed(["G1", "G2", "G3"]),
            "StageB": _probed(["G4", "G5", "G6"]),
            "FilterA": _probed(["G1", "G2", "G4", "G5"]),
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
            VariantInput(label=name, search_name="GenesByText", parameters={})
            for name in ("S1", "S2", "S3", "StageA", "StageB", "FilterA")
        ],
    )
    shared = returned(
        await combine_drafts(
            ctx, ["d1", "d2", "d3"], CombineOp.UNION, label="Shared exposure"
        ),
        CombineDraftsResult,
    )
    branch_a = returned(
        await combine_drafts(
            ctx,
            [shared.handle, "d4", "d6"],
            CombineOp.INTERSECT,
            label="Stage A branch",
        ),
        CombineDraftsResult,
    )
    branch_b = returned(
        await combine_drafts(
            ctx,
            [shared.handle, "d5", "d6"],
            CombineOp.INTERSECT,
            label="Stage B branch",
        ),
        CombineDraftsResult,
    )
    unfactored = returned(
        await combine_drafts(
            ctx,
            [branch_a.handle, branch_b.handle],
            CombineOp.UNION,
            label="Unfactored union",
        ),
        CombineDraftsResult,
    )

    with pytest.raises(ModelRetry, match="cloned step\\(s\\)"):
        await commit_strategy(ctx, unfactored.handle, description="Unfactored")

    assert ctx.deps.drafts.committed is False
    assert api.created_searches() == []
