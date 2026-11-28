"""A value binds on the scale its parameter names, from the stated requirement:
a fold cut bound on a log2 parameter binds at its log2, and a log2 value shows
the fold it stands for."""

from __future__ import annotations

from strategist.domain.log2_scale import Scale, fold_label, scale_of
from strategist.domain.strategy.constraints import (
    Constraint,
    ConstraintKind,
    ConstraintSource,
    FoldChangeValue,
)
from strategist.domain.strategy.fold_grounding import RescaledCut, rescaled_cut

_LOG2 = "log2(Fold Change)"


def _fold(cut: float, scale: Scale) -> Constraint:
    return Constraint(
        id=f"r_{scale}",
        kind=ConstraintKind.FOLD_CHANGE,
        requested_value="asked",
        label="asked",
        quote="asked",
        source=ConstraintSource.USER_EXPLICIT,
        value=FoldChangeValue(cut=cut, scale=scale),
    )


def test_a_log2_value_shows_its_fold_change() -> None:
    assert (fold_label(_LOG2, "1.5"), fold_label(_LOG2, "0.585")) == (
        "2.83-fold",
        "1.5-fold",
    )


def test_a_parameter_on_another_scale_shows_no_fold() -> None:
    assert (
        fold_label("fold difference >=", "1.5"),
        fold_label("Log2 ratio", "high"),
    ) == (
        "",
        "",
    )


def test_a_display_name_names_its_scale() -> None:
    assert [
        scale_of(_LOG2),
        scale_of("fold difference >="),
        scale_of("Minimum expression percentile"),
    ] == ["log2", "fold", None]


def test_a_stated_fold_binds_a_log2_parameter_at_its_log2() -> None:
    held = _fold(1.5, "fold")

    assert rescaled_cut(1.5, "log2", [held]) == RescaledCut(held, 0.585)


def test_a_stated_log2_cut_binds_a_fold_parameter_at_its_fold() -> None:
    held = _fold(1, "log2")

    assert rescaled_cut(1, "fold", [held]) == RescaledCut(held, 2)


def test_a_cut_stated_on_the_sites_scale_is_not_converted() -> None:
    assert [
        rescaled_cut(1, "log2", [_fold(1, "log2")]),
        rescaled_cut(2, "fold", [_fold(2, "fold")]),
    ] == [None, None]


def test_a_number_no_requirement_states_is_not_converted() -> None:
    assert [rescaled_cut(3, "log2", [_fold(1.5, "fold")])] == [None]


def test_a_parameter_that_names_neither_scale_takes_the_number_as_bound() -> None:
    assert [rescaled_cut(1.5, None, [_fold(1.5, "fold")])] == [None]
