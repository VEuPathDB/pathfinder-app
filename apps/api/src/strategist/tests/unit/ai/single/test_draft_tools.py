"""Unit tests for draft workspace tools, live get_strategy, and draft checks."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock

import pytest
from pydantic_ai import ModelRetry, RunContext
from pydantic_ai.ui.vercel_ai.response_types import DataChunk
from veupathdb.domain.parameters import StringValue
from veupathdb.domain.strategy import CombineOp, StrategyStepNode, flatten_tree
from veupathdb.errors import WDKError

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.tools.standalone import _draft_helpers, draft_tools
from strategist.ai.tools.standalone.draft_tools import (
    CombineDraftsResult,
    ProbeBatchResult,
    combine_drafts,
    probe_search,
)
from strategist.domain.root_genes import RootGenes
from strategist.domain.strategy.draft import (
    DraftFlag,
    DraftSampleRecord,
    OrganismShare,
)
from strategist.domain.strategy.session import StrategyGraph, StrategySession
from strategist.domain.unread import Unread
from strategist.services.experiment.draft_probe import ProbedSearch
from strategist.services.experiment.variant_comparison import VariantInput, VariantSpec
from strategist.services.strategies.sync_state import WDKSyncState
from strategist.tests._support.run_context import lead_run_context
from strategist.tests._support.tool_returns import returned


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
        del site_id, sample_limit
        base = responses[spec.label]
        if not extra_columns:
            return base
        extra = {col: f"val_{col}" for col in extra_columns}
        enriched = [
            DraftSampleRecord(
                gene_id=s.gene_id,
                gene_name=s.gene_name,
                product=s.product,
                organism=s.organism,
                extra={**s.extra, **extra},
            )
            for s in base.sample_genes
        ]
        return ProbedSearch(
            total_count=base.total_count,
            genome_percent=base.genome_percent,
            read_to_cap=base.read_to_cap,
            effective_params=base.effective_params,
            sample_genes=enriched,
            record_keys=base.record_keys,
            gene_ids=base.gene_ids,
            organisms=base.organisms,
            flags=base.flags,
        )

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

    out = await probe_search(ctx, [_search_input("Kinases")])
    batch = returned(out, ProbeBatchResult)
    assert len(batch.probes) == 1
    result = batch.probes[0]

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
    batch_out = await probe_search(
        ctx,
        [_search_input("Left"), _search_input("Right")],
        check_gene_ids=["G2", "G99"],
    )
    batch = returned(batch_out, ProbeBatchResult)
    assert [p.held_anchors for p in batch.probes] == [["G2"], ["G2"]]
    assert [p.not_held_anchors for p in batch.probes] == [["G99"], ["G99"]]
    assert len(batch.overlaps) == 1
    overlap = batch.overlaps[0]
    assert (
        overlap.left_handle,
        overlap.right_handle,
        overlap.overlap_count,
        overlap.only_left_count,
        overlap.only_right_count,
    ) == ("d1", "d2", 2, 1, 1)

    out = await combine_drafts(
        ctx, ["d1", "d2"], CombineOp.INTERSECT, check_gene_ids=["G2", "G99"]
    )
    result = returned(out, CombineDraftsResult)

    assert (result.handle, result.input_counts, result.combined_count) == (
        "d3",
        [3, 3],
        2,
    )
    assert (result.held_anchors, result.not_held_anchors) == (["G2"], ["G99"])
    assert result.kept_percent == pytest.approx(66.67, abs=0.01)
    assert result.added_count is None
    assert fetched == [["G2", "G3"]]
    assert [g.gene_id for g in result.sample_genes] == ["G2", "G3"]
    entry = ctx.deps.drafts.get("d3")
    assert entry is not None
    assert entry.ast.operator == CombineOp.INTERSECT
    assert entry.ast.primary_input_id == "d1"
    assert entry.ast.secondary_input_id == "d2"
    [snap] = _chunks(out.metadata, "data-draft-snapshot")
    assert snap.data["activeHandle"] == "d3"


async def test_combine_drafts_supports_nary_union_lonly_and_rejects_bad_handles(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_probe(
        monkeypatch,
        {
            "A": _probed(["G1", "G2"]),
            "B": _probed(["G2", "G3"]),
            "C": _probed(["G3", "G4"]),
        },
    )
    ctx = lead_run_context()
    await probe_search(
        ctx, [_search_input("A"), _search_input("B"), _search_input("C")]
    )

    union_out = await combine_drafts(
        ctx, ["d1", "d2", "d3"], CombineOp.UNION, label="All hits"
    )
    union_res = returned(union_out, CombineDraftsResult)
    assert union_res.handles == ["d1", "d2", "d3"]
    assert union_res.input_counts == [2, 2, 2]
    assert union_res.combined_count == 4
    assert union_res.kept_percent is None
    assert union_res.added_count == 2
    union_entry = ctx.deps.drafts.get(union_res.handle)
    assert union_entry is not None
    assert union_entry.summary.input_handles == ["d1", "d2", "d3"]
    assert union_entry.ast.primary_input is not None
    assert union_entry.ast.primary_input.operator == CombineOp.UNION
    assert union_entry.ast.secondary_input_id == "d3"

    lonly_out = await combine_drafts(ctx, ["d1", "d2"], CombineOp.LONLY)
    lonly_res = returned(lonly_out, CombineDraftsResult)
    assert lonly_res.operator == CombineOp.MINUS
    assert lonly_res.combined_count == 1
    assert lonly_res.kept_percent == 50.0

    with pytest.raises(ModelRetry, match="distinct"):
        await combine_drafts(ctx, ["d1", "d1"], CombineOp.INTERSECT)

    with pytest.raises(ModelRetry, match="first handle"):
        await combine_drafts(ctx, ["d1", "current_strategy"], CombineOp.INTERSECT)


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
    await probe_search(ctx, [_search_input("Small"), _search_input("Huge")])

    with pytest.raises(ModelRetry, match="d1, d2"):
        await combine_drafts(ctx, ["d1", "d99"], CombineOp.INTERSECT)

    with pytest.raises(ModelRetry, match="read cap"):
        await combine_drafts(ctx, ["d1", "d2"], CombineOp.INTERSECT)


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
    await probe_search(ctx, [_search_input("Right")])

    monkeypatch.setattr(
        _draft_helpers,
        "genes_of_the_strategy",
        AsyncMock(return_value=RootGenes(total=2, ids=("G1", "G2"))),
    )
    out = await combine_drafts(
        ctx, ["current_strategy", "d1"], CombineOp.INTERSECT, extra_columns=["go_terms"]
    )
    result = returned(out, CombineDraftsResult)

    assert (result.input_counts, result.combined_count) == ([2, 2], 1)
    assert result.sample_genes[0].extra == {"go_terms": "val_go_terms"}
    entry = ctx.deps.drafts.get(result.handle)
    assert entry is not None
    assert entry.ast.primary_input_id == "step_existing"
    assert entry.ast.secondary_input_id == "d1"

    monkeypatch.setattr(
        _draft_helpers,
        "genes_of_the_strategy",
        AsyncMock(return_value=Unread(reason="too large")),
    )
    with pytest.raises(ModelRetry, match="build_strategy"):
        await combine_drafts(ctx, ["current_strategy", "d1"], CombineOp.INTERSECT)


async def test_probe_and_combine_check_anchors_and_handle_unread(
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
    out_probes = await probe_search(
        ctx,
        [_search_input("Small"), _search_input("Huge")],
        check_gene_ids=["G1", "G99"],
        sample_limit=5,
        extra_columns=["go_terms"],
    )
    batch = returned(out_probes, ProbeBatchResult)
    small, huge = batch.probes
    assert (small.held_anchors, small.not_held_anchors) == (["G1"], ["G99"])
    assert small.unread_anchors == []
    assert small.sample_genes[0].extra == {"go_terms": "val_go_terms"}
    entry_checked = ctx.deps.drafts.get("d1")
    assert entry_checked is not None
    assert entry_checked.summary.checked_anchors == {"G1": True, "G99": False}
    assert (huge.held_anchors, huge.not_held_anchors) == ([], [])
    assert huge.unread_anchors == ["G1", "G99"]


async def test_probe_search_turns_wdk_500_into_build_strategy_guidance(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_probe(monkeypatch, {})
    ok = _probed(["G1", "G2"])

    async def _probe_with_500(
        site_id: str,
        spec: VariantSpec,
        *,
        sample_limit: int = 12,
        extra_columns: tuple[str, ...] = (),
    ) -> ProbedSearch:
        del site_id, sample_limit, extra_columns
        if spec.label == "BrokenSearch":
            msg = "failed"
            raise WDKError(msg, status=500)
        return ok

    monkeypatch.setattr(draft_tools, "run_probe_search", _probe_with_500)
    ctx = lead_run_context()

    out = await probe_search(
        ctx, [_search_input("OkSearch"), _search_input("BrokenSearch")]
    )
    batch = returned(out, ProbeBatchResult)
    ok_entry, broken_entry = batch.probes
    assert ok_entry.handle == "d1"
    assert broken_entry.error is not None
    assert "HTTP 500" in broken_entry.error
    assert "build_strategy" in broken_entry.error

    with pytest.raises(ModelRetry, match="build_strategy"):
        await probe_search(ctx, [_search_input("BrokenSearch")])


async def test_probe_search_flags_only_required_reference_gene_drops(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_probe(monkeypatch, {"Panel": _probed(["G1", "G2"])})
    ctx = lead_run_context()

    out = await probe_search(
        ctx,
        [_search_input("Panel")],
        reference_genes=[
            draft_tools.ReferenceGeneInput(
                gene_id="G1", role="positive", required=True
            ),
            draft_tools.ReferenceGeneInput(
                gene_id="G_REQ_MISS", name="CSP", role="positive", required=True
            ),
            draft_tools.ReferenceGeneInput(
                gene_id="G_OPT_MISS", name="TRAP", role="exploratory", required=False
            ),
        ],
    )
    batch = returned(out, ProbeBatchResult)
    by_id = {ref.gene_id: ref for ref in batch.reference_genes}
    assert by_id["G1"].name == "NAME_G1"
    assert by_id["G_REQ_MISS"].required is True
    assert by_id["G_OPT_MISS"].required is False

    flags = [f for f in batch.probes[0].flags if f.kind == "required_anchor_dropped"]
    assert len(flags) == 1
    assert "CSP (G_REQ_MISS)" in flags[0].message
    assert "G_OPT_MISS" not in flags[0].message
