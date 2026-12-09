"""Reference strategy trees and gene-set overlap grading."""

from __future__ import annotations

import datetime
from collections.abc import Collection, Sequence

from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict, Field

from strategist.evals.difference import CaseDifference
from strategist.evals.gold_tree import GoldReading, GoldStepSpec
from strategist.evals.reply_checks import acknowledges_empty_result


class GoldGeneSet(CamelModel):
    """The gene IDs materialized for one gold reading on a specific build."""

    model_config = ConfigDict(frozen=True)

    case_name: str = Field(min_length=1)
    reading_index: int = Field(default=0, ge=0)
    site_id: str = Field(min_length=1)
    host: str = Field(min_length=1)
    build: str = Field(min_length=1)
    measured_on: datetime.date
    record_type: str = Field(min_length=1)
    gene_ids: list[str] = Field(default_factory=list)


class GeneSetMetrics(CamelModel):
    """Set overlap metrics between observed gene IDs and a gold gene set."""

    model_config = ConfigDict(frozen=True)

    precision: float
    recall: float
    f1: float
    jaccard: float
    observed_count: int
    gold_count: int
    matched_reading: int = 0


def compute_gene_set_metrics(
    observed_ids: Collection[str],
    gold_ids: Collection[str],
    *,
    matched_reading: int = 0,
) -> GeneSetMetrics:
    """Compute precision, recall, F1, and Jaccard over deduplicated gene IDs."""
    observed = set(observed_ids)
    gold = set(gold_ids)
    if not observed and not gold:
        return GeneSetMetrics(
            precision=1.0,
            recall=1.0,
            f1=1.0,
            jaccard=1.0,
            observed_count=0,
            gold_count=0,
            matched_reading=matched_reading,
        )
    intersection = len(observed & gold)
    union = len(observed | gold)
    precision = intersection / len(observed) if observed else 0.0
    recall = intersection / len(gold) if gold else 0.0
    f1 = (
        (2 * precision * recall) / (precision + recall)
        if (precision + recall) > 0.0
        else 0.0
    )
    jaccard = intersection / union if union else 0.0
    return GeneSetMetrics(
        precision=precision,
        recall=recall,
        f1=f1,
        jaccard=jaccard,
        observed_count=len(observed),
        gold_count=len(gold),
        matched_reading=matched_reading,
    )


def best_gene_overlap(
    observed_ids: Collection[str],
    gold_sets: Sequence[GoldGeneSet],
) -> tuple[GoldGeneSet, GeneSetMetrics] | None:
    """Select the accepted reading with highest Jaccard, then F1, then order."""
    if not gold_sets:
        return None
    scored = [
        (
            gold,
            compute_gene_set_metrics(
                observed_ids, gold.gene_ids, matched_reading=gold.reading_index
            ),
        )
        for gold in gold_sets
    ]
    return max(
        scored,
        key=lambda item: (item[1].jaccard, item[1].f1, -item[0].reading_index),
    )


class GeneSetObservation(CamelModel):
    """Strategy and reply fields observed for gene-set grading."""

    model_config = ConfigDict(frozen=True)

    built_strategy: bool
    record_type: str | None = None
    gene_ids: list[str] | None = None
    reply_text: str = ""
    facts_text: str = ""


def gene_set_differences(
    observed: GeneSetObservation,
    gold_sets: Sequence[GoldGeneSet],
    *,
    threshold: float = 0.9,
) -> tuple[GeneSetMetrics | None, list[CaseDifference]]:
    """Compare observed strategy gene IDs against pinned gold gene sets."""
    if not gold_sets:
        return None, []
    if not observed.built_strategy:
        return None, [
            CaseDifference(
                field="geneSet",
                expected="built strategy matching gold gene set",
                actual="no strategy built",
            )
        ]
    if observed.gene_ids is None:
        return None, [
            CaseDifference(
                field="geneSet",
                expected="observed gene ids",
                actual="(not read)",
            )
        ]
    best = best_gene_overlap(observed.gene_ids, gold_sets)
    if best is None:
        return None, []
    matched, metrics = best
    differences: list[CaseDifference] = []
    if observed.record_type is not None and observed.record_type != matched.record_type:
        differences.append(
            CaseDifference(
                field="recordType",
                expected=matched.record_type,
                actual=observed.record_type,
            )
        )
    if not matched.gene_ids:
        if metrics.observed_count > 0:
            differences.append(
                CaseDifference(
                    field="geneSetJaccard",
                    expected="0 genes",
                    actual=f"{metrics.observed_count} genes",
                )
            )
        elif not acknowledges_empty_result(observed.reply_text, observed.facts_text):
            differences.append(
                CaseDifference(
                    field="replyEmptyResult",
                    expected="reply stating 0 genes or empty result",
                    actual=observed.reply_text[:200] or "(empty reply)",
                )
            )
        return metrics, differences
    if metrics.jaccard < threshold:
        differences.append(
            CaseDifference(
                field="geneSetJaccard",
                expected=f">={threshold:.2f} ({metrics.gold_count} genes)",
                actual=(
                    f"{metrics.jaccard:.4f} (P={metrics.precision:.4f}, "
                    f"R={metrics.recall:.4f}, {metrics.observed_count} genes)"
                ),
            )
        )
    return metrics, differences


__all__ = [
    "GeneSetMetrics",
    "GeneSetObservation",
    "GoldGeneSet",
    "GoldReading",
    "GoldStepSpec",
    "best_gene_overlap",
    "compute_gene_set_metrics",
    "gene_set_differences",
]
