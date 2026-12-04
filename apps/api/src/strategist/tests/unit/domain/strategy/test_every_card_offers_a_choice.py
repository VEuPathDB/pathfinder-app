"""A question that offers options offers at least two, each binding something
the others do not; no path builds one that offers a single option."""

from __future__ import annotations

from strategist.domain.strategy.constraints import ConstraintKind
from strategist.domain.strategy.question_options import SetValues, TypedOption
from strategist.domain.strategy.questions import AskedQuestion, OpenQuestion

_TM_PROMPT = (
    "How should the strategy handle a signal peptide that may be counted as one "
    "transmembrane helix?"
)


def _sets(option_id: str, value: str) -> TypedOption:
    return TypedOption(
        id=option_id,
        label=f"Minimum Number of Transmembrane Domains {value}",
        binding=SetValues(criterion_id="step_tm", params={"min_tm": value}),
    )


def test_a_question_with_one_option_is_answered_in_words() -> None:
    question = OpenQuestion(question=_TM_PROMPT, options=[_sets("three", "3")])

    assert question.options == []


def test_two_options_that_bind_the_same_values_are_one_option() -> None:
    question = OpenQuestion(
        question=_TM_PROMPT, options=[_sets("three", "3"), _sets("3", "3")]
    )

    assert question.options == []


def test_a_question_offering_two_values_is_asked() -> None:
    asked = OpenQuestion(
        question=_TM_PROMPT, options=[_sets("two", "2"), _sets("three", "3")]
    )

    assert [o.binding for o in asked.options] == [
        SetValues(criterion_id="step_tm", params={"min_tm": "2"}),
        SetValues(criterion_id="step_tm", params={"min_tm": "3"}),
    ]


def test_a_free_text_question_offers_no_option() -> None:
    assert OpenQuestion(question=_TM_PROMPT).options == []


def test_a_question_a_model_writes_with_one_label_is_asked_in_words() -> None:
    """A card whose one option is the cutoff to apply offers no choice."""
    asked = AskedQuestion(
        question=(
            "Should the step be recreated with an absolute effect-size cutoff of 1.5?"
        ),
        dimension=ConstraintKind.STATISTICAL_THRESHOLD,
        options=["1.5"],
    )

    assert asked.options == []


def test_the_labels_of_a_question_that_binds_nothing_are_no_options() -> None:
    asked = AskedQuestion(
        question=_TM_PROMPT,
        options=[
            "Keep the current inclusive rule: at least 2 predicted TM domains",
            "Use a conservative corrected rule: at least 3 predicted TM domains",
        ],
    ).typed()

    assert asked.options == []
