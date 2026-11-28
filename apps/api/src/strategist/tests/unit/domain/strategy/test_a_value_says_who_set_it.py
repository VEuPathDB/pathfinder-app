"""Every bound value carries who set it: the request, the model, the site
default or a card, and the counts measured around it."""

from __future__ import annotations

import pytest
from pydantic import ValidationError
from veupathdb.domain.parameters import MultiPickValue, NumberValue, StringValue

from strategist.domain.strategy.constraints import (
    Constraint,
    ConstraintKind,
    UntypedValue,
)
from strategist.domain.strategy.operational_spec import (
    BoundValue,
    Criterion,
    Measurement,
)
from strategist.domain.strategy.spec_replay import criterion_rebound, criterion_restated
from strategist.domain.strategy.stated_source import StatedSource
from strategist.domain.strategy.value_binding import bind_values
from strategist.domain.strategy.value_source import (
    source_kind,
    value_source,
)

from ._builders import text_leaf

_PERCENTILE = "min_expression_percentile"


def _criterion() -> Criterion:
    return Criterion(
        id="c_expr",
        text="expressed in blood stages",
        search_name="GenesByRNASeqPercentile",
        resolved_params={
            "organism": BoundValue(
                value=MultiPickValue(values=["Plasmodium falciparum 3D7"]),
                source="stated",
                basis="Plasmodium falciparum 3D7",
            ),
            _PERCENTILE: BoundValue(value=NumberValue(value=80), source="default"),
            "dataset": BoundValue(
                value=StringValue(value="pfal3D7_Blood"),
                source="chosen",
                basis="the only blood stage dataset",
            ),
        },
        measurements=[
            Measurement(kind="loosest_bound", param=_PERCENTILE, count=5120),
        ],
        result_count=1024,
    )


def test_the_defaulted_params_are_the_values_the_site_default_set() -> None:
    assert _criterion().defaulted() == [_PERCENTILE]


def test_the_param_values_are_the_bound_values_without_their_source() -> None:
    assert _criterion().param_values["dataset"] == StringValue(value="pfal3D7_Blood")


def test_the_step_parameters_carry_the_bound_values() -> None:
    assert _criterion().step_parameters[_PERCENTILE] == NumberValue(value=80)


def test_bind_values_gives_every_value_one_source() -> None:
    stated = StatedSource(words="the message names Pf3D7")
    bound = bind_values({"organism": StringValue(value="Pf3D7")}, stated, [])

    assert bound == {
        "organism": BoundValue(
            value=StringValue(value="Pf3D7"),
            source="stated",
            basis="the message names Pf3D7",
        )
    }


def test_a_source_outside_the_four_is_refused() -> None:
    with pytest.raises(ValidationError):
        BoundValue.model_validate(
            {"value": {"type": "string", "value": "x"}, "source": "guessed"}
        )


def test_a_measurement_kind_outside_the_six_is_refused() -> None:
    with pytest.raises(ValidationError):
        Measurement.model_validate({"kind": "median", "param": _PERCENTILE})


def test_a_vocabulary_label_measurement_holds_no_count() -> None:
    label = Measurement(kind="vocabulary_label", param="go_term", label="membrane")

    assert (label.count, label.label) == (None, "membrane")


def test_a_restated_value_is_held_and_forgets_its_measurements() -> None:
    restated = criterion_restated(
        _criterion(), _PERCENTILE, NumberValue(value=90), sheet=()
    )

    assert (
        restated.resolved_params[_PERCENTILE].source,
        restated.defaulted(),
        restated.measurements,
    ) == ("held", [], [])


def test_a_rebound_search_forgets_every_measurement() -> None:
    assert criterion_rebound(_criterion(), text_leaf(), None).measurements == []


_BLOOD = Constraint(
    kind=ConstraintKind.UNTYPED,
    requested_value="blood stages",
    label="blood stages",
    quote="blood stages",
    value=UntypedValue(text="blood stages"),
)


class TestTheSourceOfAValue:
    """The tool decides the source; the model never does."""

    @pytest.mark.parametrize("unset", [False, True])
    def test_a_value_a_requirement_states_is_stated(self, unset: bool) -> None:
        assert (
            source_kind(
                value_source(
                    StringValue(value="blood stages"),
                    placeholder=False,
                    unset=unset,
                    stated_by=_BLOOD,
                )
            )
            == "stated"
        )

    def test_a_value_an_answered_card_set_is_card(self) -> None:
        assert (
            source_kind(
                value_source(
                    NumberValue(value=50),
                    placeholder=False,
                    unset=False,
                    card_value=NumberValue(value=50),
                )
            )
            == "card"
        )

    def test_a_card_on_another_value_does_not_set_this_one(self) -> None:
        assert (
            source_kind(
                value_source(
                    NumberValue(value=50),
                    placeholder=False,
                    unset=False,
                    card_value=NumberValue(value=60),
                )
            )
            == "chosen"
        )

    def test_an_unstated_value_at_the_initial_display_value_is_default(self) -> None:
        assert (
            source_kind(
                value_source(NumberValue(value=80), placeholder=False, unset=True)
            )
            == "default"
        )

    def test_a_placeholder_is_default_whatever_states_it(self) -> None:
        assert (
            source_kind(
                value_source(
                    StringValue(value="blood stages"),
                    placeholder=True,
                    unset=False,
                    stated_by=_BLOOD,
                )
            )
            == "default"
        )
