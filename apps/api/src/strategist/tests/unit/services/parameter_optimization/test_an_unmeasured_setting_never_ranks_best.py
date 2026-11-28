from __future__ import annotations

from veupathdb_mcp.controls import NegativeControls, PositiveControls

from strategist.domain.evidence import NamedControlSet
from strategist.domain.unread import Unread
from strategist.services.parameter_optimization.config import (
    SweepResult,
    SweepVariantResult,
)

_NONE_RETURNED = Unread(reason="the result holds no control")


def _sweep(*variants: SweepVariantResult) -> SweepResult:
    return SweepResult(
        variants=list(variants),
        search_name="GenesByMolecularWeight",
        objective="mcc",
        control_set=NamedControlSet(id="cs-1", name="kinases"),
    )


_NOTHING_BACK = SweepVariantResult(
    variant_id="v0",
    status="success",
    positive=PositiveControls(recovered_ids=[], missed_ids=["g1", "g2", "g3"]),
    negative=NegativeControls(admitted_ids=[], excluded_ids=["n1", "n2", "n3"]),
)
_WORSE_THAN_CHANCE = SweepVariantResult(
    variant_id="v1",
    status="success",
    positive=PositiveControls(recovered_ids=["g1"], missed_ids=["g2", "g3"]),
    negative=NegativeControls(admitted_ids=["n1", "n2"], excluded_ids=["n3"]),
)


def test_a_setting_that_returns_no_control_is_not_measured() -> None:
    scored = _NOTHING_BACK.scored("v0", "GenesByMolecularWeight")

    assert (scored.mcc, scored.precision, scored.f1) == (
        _NONE_RETURNED,
        _NONE_RETURNED,
        _NONE_RETURNED,
    )


def test_a_setting_that_returns_no_control_never_ranks_best() -> None:
    sweep = _sweep(_NOTHING_BACK, _WORSE_THAN_CHANCE)

    assert sweep.best == _WORSE_THAN_CHANCE
    assert (sweep.ranked_by, round(sweep.ranking().score or 0.0, 3)) == (
        "mcc",
        -0.333,
    )


def test_a_sweep_no_setting_measures_ranks_by_recall_and_says_why() -> None:
    ranking = _sweep(_NOTHING_BACK).ranking()

    assert (ranking.metric, ranking.score, ranking.unmeasured) == (
        "sensitivity",
        0.0,
        _NONE_RETURNED,
    )
