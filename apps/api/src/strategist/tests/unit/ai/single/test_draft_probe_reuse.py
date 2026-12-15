"""Unit tests for in-memory reuse of already-probed draft searches."""

from __future__ import annotations

import pytest
from pydantic_ai import RunContext
from veupathdb.domain.parameters import StringValue

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.tools.standalone import draft_tools
from strategist.ai.tools.standalone.draft_tools import ProbeBatchResult, probe_search
from strategist.domain.strategy.draft import DraftSampleRecord, OrganismShare
from strategist.services.experiment.draft_probe import ProbedSearch
from strategist.services.experiment.variant_comparison import VariantInput, VariantSpec
from strategist.tests._support.run_context import lead_run_context
from strategist.tests._support.tool_returns import returned


def _sample(gene_id: str, product: str = "kinase") -> DraftSampleRecord:
    return DraftSampleRecord(
        gene_id=gene_id,
        gene_name=f"NAME_{gene_id}",
        product=product,
        organism="Plasmodium falciparum 3D7",
    )


def _probed(genes: list[str], *, sample_limit: int = 12) -> ProbedSearch:
    return ProbedSearch(
        total_count=len(genes),
        genome_percent=0.5,
        read_to_cap=False,
        sample_genes=[_sample(g) for g in genes[:sample_limit]],
        organisms=[
            OrganismShare(organism="Plasmodium falciparum 3D7", count=len(genes))
        ],
        record_keys=frozenset((g, "PlasmoDB") for g in genes),
        gene_ids=frozenset(genes),
        effective_params={"text_expression": "kinase"},
        flags=[],
    )


def _install_counting_probe(
    monkeypatch: pytest.MonkeyPatch,
    responses: dict[str, list[str]],
) -> list[tuple[str, tuple[str, ...]]]:
    calls: list[tuple[str, tuple[str, ...]]] = []

    async def _build(
        ctx: RunContext[LeadDeps], search: VariantInput, *, record_type: str
    ) -> VariantSpec:
        del ctx
        return VariantSpec(
            label=search.label,
            search_name=search.search_name,
            parameters={"text_expression": StringValue(value=search.label)},
            record_type=record_type,
            search_display_name=f"Display {search.label}",
        )

    async def _probe(
        site_id: str,
        spec: VariantSpec,
        *,
        sample_limit: int = 12,
        extra_columns: tuple[str, ...] = (),
    ) -> ProbedSearch:
        del site_id
        calls.append((spec.label, extra_columns))
        return _probed(responses[spec.label], sample_limit=sample_limit)

    monkeypatch.setattr(draft_tools, "build_search", _build)
    monkeypatch.setattr(draft_tools, "run_probe_search", _probe)
    return calls


async def test_probe_search_reuses_identical_draft_with_new_check_gene_ids(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = _install_counting_probe(
        monkeypatch,
        {
            "Signal peptide": ["G1", "G2", "G3"],
            "ExportPred": ["G2", "G4"],
        },
    )
    ctx = lead_run_context()

    first = returned(
        await probe_search(
            ctx,
            [
                VariantInput(
                    label="Signal peptide", search_name="GenesByText", parameters={}
                ),
                VariantInput(
                    label="ExportPred", search_name="GenesByText", parameters={}
                ),
            ],
            check_gene_ids=["G1"],
        ),
        ProbeBatchResult,
    )
    assert [(p.handle, p.held_anchors, p.not_held_anchors) for p in first.probes] == [
        ("d1", ["G1"], []),
        ("d2", [], ["G1"]),
    ]
    assert len(calls) == 2

    reused = returned(
        await probe_search(
            ctx,
            [
                VariantInput(
                    label="Signal peptide", search_name="GenesByText", parameters={}
                ),
                VariantInput(
                    label="ExportPred", search_name="GenesByText", parameters={}
                ),
            ],
            check_gene_ids=["G2", "G3", "G5"],
        ),
        ProbeBatchResult,
    )
    assert len(calls) == 2
    assert ctx.deps.drafts.order == ["d1", "d2"]
    assert [(p.handle, p.held_anchors, p.not_held_anchors) for p in reused.probes] == [
        ("d1", ["G2", "G3"], ["G5"]),
        ("d2", ["G2"], ["G3", "G5"]),
    ]
    d1_entry = ctx.deps.drafts.get("d1")
    assert d1_entry is not None
    assert d1_entry.summary.checked_anchors == {
        "G1": True,
        "G2": True,
        "G3": True,
        "G5": False,
    }


async def test_probe_search_reruns_with_extra_columns_and_dedups_same_batch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = _install_counting_probe(
        monkeypatch,
        {
            "Signal peptide": ["G1", "G2"],
        },
    )
    ctx = lead_run_context()

    batch = returned(
        await probe_search(
            ctx,
            [
                VariantInput(
                    label="Signal peptide", search_name="GenesByText", parameters={}
                ),
                VariantInput(
                    label="Signal peptide", search_name="GenesByText", parameters={}
                ),
            ],
        ),
        ProbeBatchResult,
    )
    assert [p.handle for p in batch.probes] == ["d1", "d1"]
    assert ctx.deps.drafts.order == ["d1"]
    assert len(calls) == 1

    with_cols = returned(
        await probe_search(
            ctx,
            [
                VariantInput(
                    label="Signal peptide", search_name="GenesByText", parameters={}
                ),
            ],
            extra_columns=["gene_product"],
        ),
        ProbeBatchResult,
    )
    assert [p.handle for p in with_cols.probes] == ["d2"]
    assert calls == [("Signal peptide", ()), ("Signal peptide", ("gene_product",))]
