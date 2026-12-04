from __future__ import annotations

from typing import NamedTuple

from veupathdb.domain.strategy import CombineOp

__all__ = ["MIRRORED_OPERATORS", "Join", "flat_join"]

MIRRORED_OPERATORS = {
    CombineOp.INTERSECT: CombineOp.INTERSECT,
    CombineOp.UNION: CombineOp.UNION,
    CombineOp.MINUS: CombineOp.RMINUS,
    CombineOp.RMINUS: CombineOp.MINUS,
    CombineOp.LONLY: CombineOp.RONLY,
    CombineOp.RONLY: CombineOp.LONLY,
}


class Join[T](NamedTuple):
    primary: T
    secondary: T
    operator: CombineOp


def flat_join[T](
    left: T,
    right: T,
    operator: CombineOp,
    *,
    left_nests: bool,
    right_nests: bool,
) -> Join[T]:
    mirrored = MIRRORED_OPERATORS.get(operator)
    if left_nests or not right_nests or mirrored is None:
        return Join(left, right, operator)
    return Join(right, left, mirrored)
