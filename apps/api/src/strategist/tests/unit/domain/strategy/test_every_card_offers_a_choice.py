"""A question that offers options offers at least two, each binding something
the others do not; no path builds one that offers a single option."""

from __future__ import annotations

from typing import Literal

import pytest
from pydantic import ValidationError

from strategist.domain.strategy.question_options import (
    PickClass,
    PickTail,
    TailRule,
    TypedOption,
)
from strategist.domain.strategy.questions import OpenQuestion

_PROMPT = "Which cut of fold change selects the genes you mean?"


def _tail(option_id: str, percent: Literal[5, 10]) -> TypedOption:
    rule = TailRule(end="high", percent=percent)
    return TypedOption(
        id=option_id,
        label=f"top {percent}% of fold change",
        binding=PickTail(rule=rule, variable_name="fold change"),
    )


def test_a_question_with_one_option_is_answered_in_words() -> None:
    question = OpenQuestion(question=_PROMPT, options=[_tail("top-5", 5)])

    assert question.options == []


def test_two_options_that_bind_the_same_cut_are_one_option() -> None:
    question = OpenQuestion(
        question=_PROMPT, options=[_tail("top-5", 5), _tail("five", 5)]
    )

    assert question.options == []


def test_two_options_with_one_id_are_one_option() -> None:
    twice = TypedOption(
        id="a",
        label="a",
        binding=PickClass(entity_id="e", variable_id="v", value="a"),
    )

    assert OpenQuestion(question=_PROMPT, options=[twice, twice]).options == []


def test_a_question_offering_two_cuts_is_asked() -> None:
    asked = OpenQuestion(
        question=_PROMPT, options=[_tail("top-5", 5), _tail("top-10", 10)]
    )

    assert [o.binding for o in asked.options] == [
        PickTail(rule=TailRule(end="high", percent=5), variable_name="fold change"),
        PickTail(rule=TailRule(end="high", percent=10), variable_name="fold change"),
    ]


def test_a_free_text_question_offers_no_option() -> None:
    assert OpenQuestion(question=_PROMPT).options == []


def test_a_free_text_binding_does_not_exist() -> None:
    with pytest.raises(ValidationError):
        TypedOption.model_validate(
            {"id": "other", "label": "Another floor", "binding": {"kind": "free_text"}}
        )
