from __future__ import annotations

from strategist.evals.distance import ComparisonNode, tree_from_signature

NO_STRATEGY = "(none)"


# The combines whose result does not depend on which input comes first.
_ORDER_FREE = frozenset({"INTERSECT", "UNION"})

_MIRRORED = {"RMINUS": "MINUS", "RONLY": "LONLY"}


def _operands(node: ComparisonNode, operator: str) -> list[str]:
    if node.is_combine and node.operator == operator:
        return [part for child in node.children for part in _operands(child, operator)]
    return [_canonical(node)]


def _canonical(node: ComparisonNode) -> str:
    if node.is_combine and node.operator in _ORDER_FREE:
        first, *rest = sorted(_operands(node, node.operator))
        for operand in rest:
            first = f"({first} {node.operator} {operand})"
        return first
    inputs = [_canonical(child) for child in node.children]
    if node.is_combine and node.operator in _MIRRORED:
        return f"({inputs[1]} {_MIRRORED[node.operator]} {inputs[0]})"
    if node.is_combine:
        return f"({inputs[0]} {node.operator} {inputs[1]})"
    if inputs:
        return f"{node.search_name}({inputs[0]})"
    return node.search_name


def canonical_structure(signature: str) -> str:
    """The signature with each chain of one INTERSECT or UNION operator read as
    a set of operands, so two builds that differ only in their order or nesting
    compare equal."""
    if signature == NO_STRATEGY:
        return signature
    return _canonical(tree_from_signature(signature))


__all__ = ["NO_STRATEGY", "canonical_structure"]
