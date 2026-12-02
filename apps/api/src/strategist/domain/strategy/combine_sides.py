"""The inputs of a combine whose records hold every record of its result."""

from __future__ import annotations

from enum import StrEnum

from veupathdb.domain.strategy import CombineOp


class Side(StrEnum):
    LEFT = "left"
    RIGHT = "right"


_WITHIN: dict[CombineOp, frozenset[Side]] = {
    CombineOp.INTERSECT: frozenset({Side.LEFT, Side.RIGHT}),
    CombineOp.MINUS: frozenset({Side.LEFT}),
    CombineOp.LONLY: frozenset({Side.LEFT}),
    CombineOp.RMINUS: frozenset({Side.RIGHT}),
    CombineOp.RONLY: frozenset({Side.RIGHT}),
}


def sides_holding_the_result(operator: CombineOp) -> frozenset[Side]:
    return _WITHIN.get(operator, frozenset())


def one_side_holding_the_result(operator: CombineOp) -> Side | None:
    match tuple(sides_holding_the_result(operator)):
        case (side,):
            return side
        case _:
            return None


__all__ = ["Side", "one_side_holding_the_result", "sides_holding_the_result"]
