from __future__ import annotations

from veupathdb.domain.parameters import (
    PhyleticExpression,
)

SITE = "orthomcl"
ORTHOMCL_RECORD_TYPES = ["group", "sequence", "helper"]


type Reading = frozenset[frozenset[tuple[frozenset[str], str, int, bool]]]


def _reading(expression: str) -> Reading:
    root = PhyleticExpression.parse(expression).site_reading().root
    return frozenset(
        frozenset(
            (frozenset(unit.codes), unit.op, unit.count, unit.taxa)
            for unit in PhyleticExpression(root=term).units()
        )
        for term in root.operands("OR")
    )


def same_reading(first: str, second: str) -> bool:
    return _reading(first) == _reading(second)
