"""What a control test says in one line: the counts, the metrics, the knobs."""

from __future__ import annotations

from strategist.ai.tools.standalone.control_counts import ControlCounts
from strategist.ai.tools.standalone.experiment import controls_summary


def test_the_summary_carries_recall_precision_mcc_and_the_knobs() -> None:
    counts = ControlCounts.model_validate(
        {
            "positiveRecoveredIds": [f"P{index}" for index in range(8)],
            "positiveMissedIds": ["P8", "P9"],
            "negativeAdmittedIds": ["N0", "N1"],
            "negativeExcludedIds": [f"N{index}" for index in range(2, 10)],
            "tunableParameters": ["organism", "scope"],
        }
    )

    assert controls_summary(counts) == (
        "8 of 10 positive controls recovered; "
        "recall 0.80, precision 0.80, MCC 0.60; "
        "tunable parameters: organism, scope"
    )


def test_a_positive_only_test_reports_recall_alone() -> None:
    """No negative ran, so precision 1.00 and MCC 0.00 are not measurements."""
    counts = ControlCounts.model_validate(
        {
            "positiveRecoveredIds": ["P0", "P1", "P2"],
            "positiveMissedIds": ["P3", "P4"],
            "tunableParameters": [],
        }
    )

    assert controls_summary(counts) == (
        "3 of 5 positive controls recovered; "
        "recall 0.60, no negative controls tested; "
        "no tunable parameters"
    )


def test_a_negatives_only_test_counts_its_negatives() -> None:
    counts = ControlCounts.model_validate(
        {
            "negativeAdmittedIds": ["PF3D7_0508800", "PF3D7_1215900"],
            "negativeExcludedIds": [f"PF3D7_{n:07d}" for n in range(1, 39)],
            "tunableParameters": [],
        }
    )

    assert controls_summary(counts) == (
        "40 negative controls: 2 returned; no tunable parameters"
    )


def test_a_test_that_ran_no_controls_measures_nothing() -> None:
    assert controls_summary(ControlCounts()) == (
        "no controls tested; no tunable parameters"
    )
