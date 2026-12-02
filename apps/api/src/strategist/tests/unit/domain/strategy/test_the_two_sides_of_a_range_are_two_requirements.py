"""A range the researcher states is held as its lower and its upper bound, though
both carry the same words, and a framing pass can tell them apart."""

from __future__ import annotations

from typing import Literal

from strategist.domain.strategy.constraints import (
    Constraint,
    ConstraintKind,
    ConstraintSource,
    CountValue,
)
from strategist.domain.strategy.requirement_reports import requirements_block
from strategist.domain.strategy.stated_requirements import (
    identified,
    with_requirements,
)

_WORDS = "2 to 99 transmembrane domains"


def _bound(
    op: Literal[">=", "<="], number: float, feature: str = "transmembrane domains"
) -> Constraint:
    return Constraint(
        kind=ConstraintKind.COUNT,
        label=_WORDS,
        requested_value=_WORDS,
        source=ConstraintSource.USER_EXPLICIT,
        quote=_WORDS,
        value=CountValue(feature=feature, op=op, value=number),
    )


def _held_after(*messages: list[Constraint]) -> list[Constraint]:
    held: list[Constraint] = []
    for stated in messages:
        held = with_requirements(held, identified(stated, held)).live
    return held


def test_both_bounds_of_a_range_are_held() -> None:
    low, high = _bound(">=", 2), _bound("<=", 99)

    assert _held_after([low, high]) == [low, high]


def test_a_range_stated_again_adds_nothing() -> None:
    low, high = _bound(">=", 2), _bound("<=", 99)
    again = [_bound(">=", 2, feature="TM domains"), _bound("<=", 99)]

    assert _held_after([low, high], again) == [low, high]


def test_the_list_a_pass_reads_names_the_side_of_each_bound() -> None:
    assert requirements_block([_bound(">=", 2), _bound("<=", 99)]) == (
        "## Requirements the researcher stated\n"
        "- R1 (count, lower bound): 2 to 99 transmembrane domains\n"
        "- R2 (count, upper bound): 2 to 99 transmembrane domains"
    )
