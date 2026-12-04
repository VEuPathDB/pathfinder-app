"""Every option a question card offers carries what answering it binds: values
on a criterion, or the withdrawal or keeping of a requirement. A label is never
a requirement, so a question that binds no slot offers no option."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from strategist.domain.strategy.question_options import (
    Keep,
    SetValues,
    TypedOption,
    Withdraw,
)
from strategist.domain.strategy.questions import AskedQuestion, OpenQuestion

_PERCENTILE = "min_expression_percentile"


def test_the_leads_question_is_answered_in_the_researchers_words() -> None:
    typed = AskedQuestion(
        question="Which organism?", options=["P. vivax", "P. knowlesi"]
    ).typed()

    assert typed.options == []


def test_a_free_text_binding_does_not_exist() -> None:
    with pytest.raises(ValidationError):
        TypedOption.model_validate(
            {"id": "other", "label": "Another floor", "binding": {"kind": "free_text"}}
        )


def test_a_withdraw_option_names_the_requirement_key() -> None:
    option = TypedOption(
        id="drop-exported",
        label="Drop the exported requirement",
        binding=Withdraw(constraint_id="other:exported"),
    )

    keep = TypedOption(
        id="keep-exported",
        label="Keep the exported requirement",
        binding=Keep(constraint_id="other:exported"),
    )

    assert OpenQuestion(question="Drop it?", options=[option, keep]).options == [
        option,
        keep,
    ]


def test_two_options_with_one_id_are_one_option() -> None:
    twice = TypedOption(id="a", label="a", binding=Keep(constraint_id="other:a"))

    assert OpenQuestion(question="Which?", options=[twice, twice]).options == []


def test_a_set_values_binding_sets_at_least_one_value() -> None:
    with pytest.raises(ValidationError):
        SetValues(criterion_id="c_expr", params={})


def test_an_option_round_trips_through_its_wire_form() -> None:
    option = TypedOption(
        id="50",
        label="50",
        binding=SetValues(criterion_id="c_expr", params={_PERCENTILE: "50"}),
    )

    dumped = option.model_dump(by_alias=True, mode="json")

    assert (dumped["binding"]["criterionId"], TypedOption.model_validate(dumped)) == (
        "c_expr",
        option,
    )
