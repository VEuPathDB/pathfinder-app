"""A criterion's reason rides the spec and the stored words of its step."""

from __future__ import annotations

from veupathdb.domain.strategy import StrategyAst

from strategist.domain.strategy.operational_spec import (
    Criterion,
    OperationalSpec,
    SpecStructure,
)
from strategist.domain.strategy.step_words import StepWords, step_words
from strategist.tests._support.controls_rationale import controls_chosen

from ._builders import graph_of, spec_leaf, three_step_root

_CHOSEN = controls_chosen("GenesByText")
_TEXT = Criterion(
    id="c_text",
    text="protease genes",
    search_name="GenesByText",
    search_display_name="Gene Text Search",
    rationale=_CHOSEN,
)


def _spec(*criteria: Criterion) -> OperationalSpec:
    return OperationalSpec(
        goal="g",
        criteria=list(criteria),
        structure=SpecStructure(root=spec_leaf(criteria[0].id)),
    )


def test_the_words_carry_each_criterions_reason_by_its_id() -> None:
    words = step_words(_spec(_TEXT))

    assert (words.criterion_texts, words.rationales) == (
        {"c_text": "protease genes"},
        {"c_text": _CHOSEN},
    )


def test_newer_words_replace_a_steps_reason_and_forget_a_removed_step() -> None:
    graph = graph_of(three_step_root())
    graph.note_words(StepWords(rationales={"step_text": _CHOSEN, "gone": _CHOSEN}))
    rebound = _CHOSEN.model_copy(update={"basis": "kinase"})

    graph.note_words(StepWords(rationales={"step_text": rebound}))

    assert graph.words.rationales == {"step_text": rebound}


def test_words_that_speak_for_a_step_without_a_reason_drop_the_old_one() -> None:
    graph = graph_of(three_step_root())
    graph.note_words(StepWords(rationales={"step_text": _CHOSEN}))

    graph.note_words(StepWords(criterion_texts={"step_text": "proteases again"}))

    assert (graph.words.criterion_texts, graph.words.rationales) == (
        {"step_text": "proteases again"},
        {},
    )


def test_words_about_other_steps_keep_a_steps_reason() -> None:
    graph = graph_of(three_step_root())
    graph.note_words(StepWords(rationales={"step_text": _CHOSEN}))

    graph.note_words(StepWords(criterion_texts={"step_go": "proteolysis"}))

    assert graph.words.rationales == {"step_text": _CHOSEN}


def test_words_stored_before_reasons_existed_read_back_with_none() -> None:
    ast = StrategyAst(
        record_type="transcript",
        root=three_step_root(),
        metadata={"criterionTexts": {"step_text": "protease genes"}},
    )

    assert StepWords.of(ast) == StepWords(
        criterion_texts={"step_text": "protease genes"}
    )


def test_a_stored_reason_that_does_not_parse_is_absent() -> None:
    ast = StrategyAst(
        record_type="transcript",
        root=three_step_root(),
        metadata={"rationales": {"step_text": {"kind": "search", "basis": "vibes"}}},
    )

    assert StepWords.of(ast).rationales == {}
