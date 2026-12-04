"""A criterion the controls chose states the counts its own step returned."""

from __future__ import annotations

from pydantic import TypeAdapter

from strategist.domain.strategy.step_rationale import (
    ControlsInforms,
    ControlsRationale,
    StepRationale,
)
from strategist.domain.strategy.step_words import StepWords
from strategist.tests._support.controls_rationale import controls_chosen


def _chosen(informs: ControlsInforms = "recovering") -> ControlsRationale:
    return controls_chosen(informs=informs)


def test_a_recovering_criterion_is_decided_by_its_positives() -> None:
    chosen = _chosen()

    assert (chosen.term, chosen.short) == (
        "42 of 80 positives",
        "recovers 42 of 80 positives, admits 0 of 40 negatives",
    )


def test_an_excluding_criterion_is_decided_by_its_negatives() -> None:
    assert _chosen("excluding").term == "0 of 40 negatives"


def test_the_line_names_the_counts_the_size_and_the_basis() -> None:
    assert _chosen().line() == (
        "chosen by the controls: recovers 42 of 80 positives, admits 0 of 40 "
        "negatives, 637 genes (GO:0044217 other organism part)"
    )


def test_both_unions_read_the_controls_kind_back() -> None:
    dumped = _chosen().model_dump(by_alias=True, mode="json")

    assert TypeAdapter(ControlsRationale).validate_python(dumped) == _chosen()
    assert TypeAdapter(StepRationale).validate_python(dumped) == _chosen()


def test_a_stored_strategy_keeps_the_controls_reason_of_its_step() -> None:
    words = StepWords(rationales={"step_a": _chosen()})

    stored = StepWords.model_validate(words.model_dump(by_alias=True, mode="json"))

    assert stored.rationale_of("step_a", "GenesByGoTerm") == _chosen()
    assert stored.rationale_of("step_a", "GenesByText") is None
