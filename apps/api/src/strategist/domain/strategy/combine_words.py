from __future__ import annotations

from veupathdb.domain.strategy import CombineOp

_WORDS: dict[CombineOp, str] = {
    CombineOp.INTERSECT: "In both",
    CombineOp.UNION: "In either",
    CombineOp.MINUS: "In the first, not the second",
    CombineOp.RMINUS: "In the second, not the first",
    CombineOp.LONLY: "The first, ignoring the second",
    CombineOp.RONLY: "The second, ignoring the first",
    CombineOp.COLOCATE: "Near the second",
}


EVERY_COMBINE_WORDS: frozenset[str] = frozenset(_WORDS.values())


def combine_words(operator: CombineOp) -> str:
    return _WORDS[operator]


__all__ = ["EVERY_COMBINE_WORDS", "combine_words"]
