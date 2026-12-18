"""Unit tests for plain-English draft tool summaries and display names."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic_ai import RunContext
from pydantic_ai.ui.vercel_ai.response_types import DataChunk
from veupathdb.domain.parameters import StringValue
from veupathdb.domain.strategy import CombineOp

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.tools.standalone import _draft_helpers, draft_tools
from strategist.ai.tools.standalone.draft_tools import (
    ProbeBatchResult,
    combine_drafts,
    probe_search,
)
from strategist.domain.strategy.draft import DraftSampleRecord
from strategist.services.experiment.draft_probe import ProbedSearch
from strategist.services.experiment.variant_comparison import VariantInput, VariantSpec
from strategist.tests._support.run_context import lead_run_context
from strategist.tests._support.tool_returns import returned


def _probed(genes: list[str]) -> ProbedSearch:
    return ProbedSearch(
        total_count=len(genes),
        genome_percent=0.5,
        read_to_cap=False,
        sample_genes=[
            DraftSampleRecord(
                gene_id=genes[0],
                gene_name=f"NAME_{genes[0]}",
                product="kinase",
                organism="Plasmodium falciparum 3D7",
            )
        ],
        organisms=[],
        record_keys=frozenset((g, "PlasmoDB") for g in genes),
        gene_ids=frozenset(genes),
        effective_params={"text_expression": "kinase"},
        flags=[],
    )


def _search_input(label: str) -> VariantInput:
    return VariantInput(label=label, search_name="GenesByText", parameters={})


def _chunks(metadata: list[Any] | None, kind: str) -> list[DataChunk]:
    return [c for c in (metadata or []) if isinstance(c, DataChunk) and c.type == kind]


async def test_draft_tool_summaries_use_display_names_and_plain_english(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    responses = {
        "Secretory": _probed(["G1", "G2", "G3"]),
        "Membrane": _probed(["G2", "G3"]),
    }
    display_by_label = {
        "Secretory": "Predicted Signal Peptide",
        "Membrane": "Transmembrane Domain Count",
    }

    async def _build_named(
        ctx: RunContext[LeadDeps], search: VariantInput, *, record_type: str
    ) -> VariantSpec:
        del ctx
        return VariantSpec(
            label=search.label,
            search_name=search.search_name,
            search_display_name=display_by_label[search.label],
            parameters={"text_expression": StringValue(value=search.label)},
            record_type=record_type,
            display_names={"text_expression": "Text expression"},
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
        return [
            DraftSampleRecord(
                gene_id=gid,
                product=f"fetched {gid}",
                organism="Plasmodium falciparum 3D7",
            )
            for gid in gene_ids
        ]

    monkeypatch.setattr(draft_tools, "build_search", _build_named)
    monkeypatch.setattr(draft_tools, "run_probe_search", _probe)
    monkeypatch.setattr(_draft_helpers, "run_fetch_sample_details", _details)
    ctx = lead_run_context(tool_call_id="c1")

    single = await probe_search(
        ctx,
        [_search_input("Secretory")],
        explanation="Testing signal peptide filter with known control.",
    )
    [single_summary] = _chunks(single.metadata, "data-tool-summary")
    assert single_summary.data["action"] == 'Checked search "Predicted Signal Peptide"'
    assert single_summary.data["result"] == "3 genes"
    assert (
        returned(single, ProbeBatchResult).explanation
        == "Testing signal peptide filter with known control."
    )
    assert returned(single, ProbeBatchResult).probes[0].search_name == "GenesByText"
    assert returned(single, ProbeBatchResult).probes[0].record_type == "transcript"
    assert (
        returned(single, ProbeBatchResult).probes[0].search_display_name
        == "Predicted Signal Peptide"
    )
    assert returned(single, ProbeBatchResult).probes[0].parameter_summary == (
        "Text expression: Secretory"
    )

    batch = await probe_search(
        ctx, [_search_input("Secretory"), _search_input("Membrane")]
    )
    [batch_summary] = _chunks(batch.metadata, "data-tool-summary")
    assert batch_summary.data["action"] == "Checked 2 searches"
    assert batch_summary.data["result"] == (
        "Predicted Signal Peptide: 3, Transmembrane Domain Count: 2"
    )

    combined = await combine_drafts(ctx, ["d1", "d3"], CombineOp.INTERSECT)
    [comb_summary] = _chunks(combined.metadata, "data-tool-summary")
    assert comb_summary.data["action"] == "Intersected Secretory and Membrane"
    assert "d1" not in comb_summary.data["action"]
    assert "d3" not in comb_summary.data["action"]
    assert comb_summary.data["result"] == "2 genes (67% kept)"
