"""Unit tests for gold strategy specs and gene-set overlap grading."""

from __future__ import annotations

import datetime
from typing import cast

import pytest
from pydantic import ValidationError
from veupathdb.domain.strategy import CombineOp
from veupathdb.wdk import NewStepSpec, StrategyAPI, WDKIdentifier

from strategist.devtools.benchmark_golds import build_gold_tree
from strategist.evals.geneset import (
    GeneSetObservation,
    GoldGeneSet,
    GoldStepSpec,
    best_gene_overlap,
    compute_gene_set_metrics,
    gene_set_differences,
)


def _gold(
    gene_ids: list[str],
    *,
    reading_index: int = 0,
    record_type: str = "transcript",
) -> GoldGeneSet:
    return GoldGeneSet(
        case_name="sample-case",
        reading_index=reading_index,
        site_id="plasmodb",
        host="muharram.plasmodb.org",
        build="72",
        measured_on=datetime.date(2026, 12, 9),
        record_type=record_type,
        gene_ids=gene_ids,
    )


def test_gold_step_spec_rejects_combine_without_both_inputs() -> None:
    leaf = GoldStepSpec(search_name="GenesWithSignalPeptide")
    with pytest.raises(ValidationError):
        GoldStepSpec(
            search_name="__combine__",
            operator=CombineOp.INTERSECT,
            primary_input=leaf,
        )


def test_gold_step_spec_rejects_secondary_input_without_operator() -> None:
    leaf = GoldStepSpec(search_name="GenesWithSignalPeptide")
    with pytest.raises(ValidationError):
        GoldStepSpec(
            search_name="GenesByOrthologs",
            primary_input=leaf,
            secondary_input=leaf,
        )


def test_compute_gene_set_metrics_exact_and_partial_overlap() -> None:
    exact = compute_gene_set_metrics(["G1", "G2", "G1"], ["G2", "G1"])
    assert (exact.precision, exact.recall, exact.f1, exact.jaccard) == (
        1.0,
        1.0,
        1.0,
        1.0,
    )
    assert (exact.observed_count, exact.gold_count) == (2, 2)

    partial = compute_gene_set_metrics(
        ["G1", "G2", "G3"], ["G2", "G3", "G4"], matched_reading=1
    )
    assert partial.precision == pytest.approx(2 / 3)
    assert partial.recall == pytest.approx(2 / 3)
    assert partial.f1 == pytest.approx(2 / 3)
    assert partial.jaccard == pytest.approx(0.5)
    assert partial.matched_reading == 1


def test_compute_gene_set_metrics_both_empty_is_one() -> None:
    empty = compute_gene_set_metrics([], [])
    assert (empty.precision, empty.recall, empty.f1, empty.jaccard) == (
        1.0,
        1.0,
        1.0,
        1.0,
    )


def test_best_gene_overlap_picks_highest_jaccard_then_lowest_index() -> None:
    readings = [
        _gold(["G1", "G2"], reading_index=0),
        _gold(["G3", "G4"], reading_index=1),
    ]
    picked = best_gene_overlap(["G3", "G4"], readings)
    assert picked is not None
    matched, metrics = picked
    assert matched.reading_index == 1
    assert metrics.jaccard == 1.0


def test_gene_set_differences_passes_at_or_above_threshold() -> None:
    golds = [_gold([f"G{i}" for i in range(10)])]
    metrics, diffs = gene_set_differences(
        GeneSetObservation(
            built_strategy=True,
            record_type="transcript",
            gene_ids=[f"G{i}" for i in range(9)],
            reply_text="Found 9 genes.",
        ),
        golds,
        threshold=0.9,
    )
    assert diffs == []
    assert metrics is not None
    assert metrics.jaccard == 0.9


def test_gene_set_differences_fails_below_threshold() -> None:
    golds = [_gold([f"G{i}" for i in range(10)])]
    metrics, diffs = gene_set_differences(
        GeneSetObservation(
            built_strategy=True,
            record_type="transcript",
            gene_ids=[f"G{i}" for i in range(8)],
            reply_text="Found 8 genes.",
        ),
        golds,
        threshold=0.9,
    )
    assert metrics is not None
    assert metrics.jaccard == 0.8
    assert [(d.field, d.expected) for d in diffs] == [
        ("geneSetJaccard", ">=0.90 (10 genes)")
    ]


def test_empty_gold_fails_without_build_or_with_silent_reply() -> None:
    golds = [_gold([])]
    _, no_build = gene_set_differences(
        GeneSetObservation(built_strategy=False, reply_text="0 genes."),
        golds,
        threshold=0.9,
    )
    _, silent = gene_set_differences(
        GeneSetObservation(
            built_strategy=True,
            record_type="transcript",
            gene_ids=[],
            reply_text="",
        ),
        golds,
        threshold=0.9,
    )
    _, acknowledged = gene_set_differences(
        GeneSetObservation(
            built_strategy=True,
            record_type="transcript",
            gene_ids=[],
            reply_text="The strategy returned 0 genes.",
        ),
        golds,
        threshold=0.9,
    )
    assert [d.field for d in no_build] == ["geneSet"]
    assert [d.field for d in silent] == ["replyEmptyResult"]
    assert acknowledged == []


def test_gene_set_differences_fails_on_record_type_mismatch() -> None:
    golds = [_gold(["G1", "G2"], record_type="transcript")]
    _, diffs = gene_set_differences(
        GeneSetObservation(
            built_strategy=True,
            record_type="gene",
            gene_ids=["G1", "G2"],
            reply_text="Found 2 genes.",
        ),
        golds,
        threshold=0.9,
    )
    assert [(d.field, d.expected, d.actual) for d in diffs] == [
        ("recordType", "transcript", "gene")
    ]


class _FakeBuildApi:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, str]] = []
        self._next_id = 0

    async def create_step(self, spec: NewStepSpec, record_type: str) -> WDKIdentifier:
        self._next_id += 1
        self.calls.append(("create_step", spec.search_name, record_type))
        return WDKIdentifier(id=self._next_id)

    async def create_transform_step(
        self, spec: NewStepSpec, input_step_id: int, record_type: str
    ) -> WDKIdentifier:
        del input_step_id
        self._next_id += 1
        self.calls.append(("create_transform_step", spec.search_name, record_type))
        return WDKIdentifier(id=self._next_id)


@pytest.mark.asyncio
async def test_build_gold_tree_supports_colocate_and_cross_record_transforms() -> None:
    pathway_leaf = GoldStepSpec(
        search_name="PathwaysByText",
        record_type="pathway",
        parameters={"text_expression": "isoprenoid"},
    )
    transformed = GoldStepSpec(
        search_name="GenesByPathwaysTransform",
        primary_input=pathway_leaf,
        parameters={"organism": '["Plasmodium falciparum 3D7"]'},
    )
    tm_leaf = GoldStepSpec(
        search_name="GenesByTransmembraneDomains",
        parameters={"min_tm": "1", "max_tm": "99"},
    )
    coloc = GoldStepSpec(
        search_name="GenesBySpanLogic",
        operator=CombineOp.COLOCATE,
        primary_input=transformed,
        secondary_input=tm_leaf,
        parameters={"span_operation": "overlap", "span_output": "a"},
    )
    api = _FakeBuildApi()
    root_id, step_tree = await build_gold_tree(
        cast("StrategyAPI", api), "transcript", coloc
    )
    assert root_id == 4
    assert api.calls == [
        ("create_step", "PathwaysByText", "pathway"),
        ("create_transform_step", "GenesByPathwaysTransform", "transcript"),
        ("create_step", "GenesByTransmembraneDomains", "transcript"),
        ("create_transform_step", "GenesBySpanLogic", "transcript"),
    ]
    assert step_tree.primary_input is not None
    assert step_tree.secondary_input is not None
