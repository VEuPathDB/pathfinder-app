"""The combines the reader returns name the placed combine and the stated operators."""

from __future__ import annotations

from veupathdb.domain.strategy import CombineOp

from strategist.domain.message_reading import StatedCombine, StatedRequest
from strategist.domain.strategy.named_combine import NamedCombine

_FLIP = "flip the last combine to a UNION"
_INNER = "make the inner one an intersection"


def _request(*combines: StatedCombine) -> StatedRequest:
    return StatedRequest(combines=list(combines))


def test_the_one_placed_combine_is_the_named_combine() -> None:
    request = _request(
        StatedCombine(quote=_FLIP, operator=CombineOp.UNION, position="root")
    )

    assert request.named_combine() == NamedCombine(
        position="root", operator=CombineOp.UNION
    )


def test_two_placed_combines_name_no_single_one() -> None:
    request = _request(
        StatedCombine(quote=_FLIP, operator=CombineOp.UNION, position="root"),
        StatedCombine(quote=_INNER, operator=CombineOp.INTERSECT, position="deepest"),
    )

    assert [request.named_combine()] == [None]


def test_an_unplaced_combine_names_no_combine_and_states_its_operator() -> None:
    request = _request(StatedCombine(quote="minus", operator=CombineOp.MINUS))

    assert (request.named_combine(), request.stated_operators()) == (
        None,
        frozenset({CombineOp.MINUS}),
    )


def test_every_combine_states_its_operator() -> None:
    request = _request(
        StatedCombine(quote=_FLIP, operator=CombineOp.UNION, position="root"),
        StatedCombine(quote=_INNER, operator=CombineOp.INTERSECT),
    )

    assert request.stated_operators() == frozenset(
        {CombineOp.UNION, CombineOp.INTERSECT}
    )


def test_a_combine_quoted_outside_the_message_is_dropped() -> None:
    request = _request(
        StatedCombine(quote=_FLIP, operator=CombineOp.UNION, position="root")
    )

    assert request.quotes_outside("flip it") == [_FLIP]
    assert request.within("flip it", {}, []).combines == []
