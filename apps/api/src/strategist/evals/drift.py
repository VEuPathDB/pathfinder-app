"""The verdict on one run when the case records a count: pass, re-measure or fail.

VEuPathDB data moves between site builds and a step layout does not. So a
changed layout, reply or gate fails on any build, and a root count off by more
than the tolerance on a new build asks for the count to be measured again.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal

from veupathdb.domain.parameters import PhyleticTree

from strategist.evals.case import EvalCase
from strategist.evals.difference import CaseDifference
from strategist.evals.geneset import GoldGeneSet
from strategist.evals.scoring import ObservedOutcome, answered_count, score_case

DriftVerdict = Literal["pass", "re-measure", "fail"]

_TOLERANCE_FLOOR = 5
_TOLERANCE_SHARE = 0.10


def _tolerance(count: int) -> float:
    """How far a count may move on a new build: 5 genes or 10 %, the larger."""
    return max(_TOLERANCE_FLOOR, _TOLERANCE_SHARE * count)


def count_difference(
    case: EvalCase,
    observed: ObservedOutcome,
    build_now: str,
) -> CaseDifference | None:
    """The recorded root count against the produced one, each with its build."""
    recorded = case.expected.root_count
    produced = answered_count(case.expected, observed)
    if recorded is None or produced == recorded.count:
        return None
    return CaseDifference(
        field="rootCount",
        expected=f"{recorded.count} (build {recorded.build})",
        actual=f"{produced} (build {build_now})",
    )


def classify(
    case: EvalCase,
    observed: ObservedOutcome,
    build_now: str,
    *,
    taxonomy: PhyleticTree | None,
    gold_sets: Sequence[GoldGeneSet] = (),
) -> DriftVerdict:
    """Every difference but the count fails; the count alone drifts only on a new build."""
    if score_case(case, observed, taxonomy, gold_sets=gold_sets).differences:
        return "fail"
    if gold_sets:
        return "pass"
    recorded = case.expected.root_count
    produced = answered_count(case.expected, observed)
    if recorded is None or produced == recorded.count:
        return "pass"
    if produced is None or build_now == recorded.build:
        return "fail"
    if abs(produced - recorded.count) <= _tolerance(recorded.count):
        return "pass"
    return "re-measure"


__all__ = ["DriftVerdict", "classify", "count_difference"]
