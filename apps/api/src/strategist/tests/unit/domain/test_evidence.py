"""The evidence card's values agree with the lists and counts they are read from."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from strategist.domain.control_enrichment import ControlEnrichment
from strategist.domain.evidence import (
    ControlSetEvidence,
    ControlTestEvidence,
)

_RECOVERED = [f"PF3D7_{index:07d}" for index in range(7)]
_MISSED = ["PF3D7_0000007", "PF3D7_0000008", "PF3D7_0000009"]
_ADMITTED = ["PF3D7_1000000"]
_EXCLUDED = [f"PF3D7_{index:07d}" for index in range(1000001, 1000012)]


def _positive() -> ControlSetEvidence:
    return ControlSetEvidence(returned=_RECOVERED, not_returned=_MISSED)


def _negative() -> ControlSetEvidence:
    return ControlSetEvidence(returned=_ADMITTED, not_returned=_EXCLUDED)


def test_a_control_set_reads_its_counts_from_its_lists() -> None:
    dumped = _positive().model_dump(by_alias=True)

    assert dumped["controlsCount"] == 10
    assert dumped["returnedCount"] == 7
    assert dumped["rate"] == pytest.approx(0.7)


def test_a_control_set_with_no_id_is_refused() -> None:
    with pytest.raises(ValidationError, match="at least one id"):
        ControlSetEvidence(returned=[], not_returned=[])


def test_an_id_filed_on_both_lists_is_refused() -> None:
    with pytest.raises(ValidationError, match="PF3D7_0000007"):
        ControlSetEvidence(
            returned=["PF3D7_0000007"], not_returned=["PF3D7_0000007", "PF3D7_1"]
        )


def _enrichment(**changes: int | float) -> ControlEnrichment:
    fields: dict[str, int | float] = {
        "population": 22,
        "positives": 10,
        "returned": 8,
        "positives_returned": 7,
        "p_value": 0.00297,
    }
    fields.update(changes)
    return ControlEnrichment.model_validate(fields)


def test_the_enrichment_row_matches_the_two_sets_it_reads() -> None:
    tested = ControlTestEvidence(
        tested_label="Genes by Molecular Weight",
        wdk_step_id=440299573,
        positive=_positive(),
        negative=_negative(),
        enrichment=_enrichment(),
    )

    assert tested.enrichment is not None
    assert tested.enrichment.positives_returned == 7


def test_an_enrichment_whose_counts_differ_from_the_sets_is_refused() -> None:
    with pytest.raises(ValidationError, match="enrichment"):
        ControlTestEvidence(
            tested_label="Genes by Molecular Weight",
            positive=_positive(),
            negative=_negative(),
            enrichment=_enrichment(positives_returned=8),
        )


def test_an_enrichment_needs_both_kinds() -> None:
    with pytest.raises(ValidationError, match="both"):
        ControlTestEvidence(
            tested_label="Genes by Molecular Weight",
            positive=_positive(),
            enrichment=_enrichment(),
        )


def test_a_test_with_no_control_set_is_refused() -> None:
    with pytest.raises(ValidationError, match="control set"):
        ControlTestEvidence(tested_label="Genes by Molecular Weight")
