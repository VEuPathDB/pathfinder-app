from __future__ import annotations

import pytest
from veupathdb_mcp.controls import PositiveControls

from strategist.domain.evidence import NamedControlSet
from strategist.domain.unread import Unread
from strategist.services.experiment.scored_comparison import Objective
from strategist.services.parameter_optimization.config import (
    SweepResult,
    SweepVariantResult,
)

_NO_NEGATIVES = Unread(reason="no negative controls")
_POSITIVES_ONLY = SweepVariantResult(
    variant_id="v1",
    status="success",
    positive=PositiveControls(
        recovered_ids=["PF3D7_0100100", "PF3D7_0100200", "PF3D7_0100300"],
        missed_ids=["PF3D7_0100400"],
    ),
)


def test_positives_alone_measure_no_precision_and_no_mcc() -> None:
    scored = _POSITIVES_ONLY.scored("v1", "GenesByTaxon")

    assert (scored.sensitivity, scored.precision, scored.mcc) == (
        0.75,
        _NO_NEGATIVES,
        _NO_NEGATIVES,
    )


@pytest.mark.parametrize("objective", ["f1", "mcc", "precision", "balanced_accuracy"])
def test_positives_alone_rank_by_recall(objective: Objective) -> None:
    sweep = SweepResult(
        variants=[_POSITIVES_ONLY],
        search_name="GenesByTaxon",
        objective=objective,
        control_set=NamedControlSet(id="cs-1", name="kinases"),
    )

    ranking = sweep.ranking()
    assert (sweep.ranked_by, ranking.score, ranking.unmeasured, sweep.best) == (
        "sensitivity",
        0.75,
        _NO_NEGATIVES,
        _POSITIVES_ONLY,
    )
