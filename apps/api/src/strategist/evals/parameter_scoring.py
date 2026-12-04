from __future__ import annotations

from strategist.evals.case import ExpectedOutcome
from strategist.evals.difference import CaseDifference
from strategist.evals.distance import ComparisonNode, tree_from_signature


def expected_tree(expected: ExpectedOutcome) -> ComparisonNode | None:
    """The shape the case states, carrying the parameters it names."""
    if expected.structure is None:
        return None
    return _with_parameters(
        tree_from_signature(expected.structure),
        expected.parameters,
    )


def _with_parameters(
    node: ComparisonNode,
    by_search: dict[str, dict[str, str]],
) -> ComparisonNode:
    return node.model_copy(
        update={
            "parameters": dict(by_search.get(node.search_name, {})),
            "children": tuple(
                _with_parameters(child, by_search) for child in node.children
            ),
        },
    )


def parameter_differences(
    expected: dict[str, dict[str, str]],
    tree: ComparisonNode | None,
) -> list[CaseDifference]:
    """One difference per named parameter the produced strategy disagrees on."""
    if not expected or tree is None:
        return []
    produced = _parameters_by_search(tree)
    differences: list[CaseDifference] = []
    for search, wanted in sorted(expected.items()):
        steps = produced.get(search, [])
        for name, value in sorted(wanted.items()):
            got = (
                ["(no such search)"]
                if not steps
                else [carried.get(name, "(unset)") for carried in steps]
            )
            differences.extend(
                CaseDifference(
                    field=f"parameters.{search}.{name}",
                    expected=value,
                    actual=actual,
                )
                for actual in dict.fromkeys(got)
                if actual != value
            )
    return differences


def _parameters_by_search(node: ComparisonNode) -> dict[str, list[dict[str, str]]]:
    """The parameters of every step, grouped by the search each runs."""
    carried: dict[str, list[dict[str, str]]] = {}
    if node.parameters:
        carried[node.search_name] = [dict(node.parameters)]
    for child in node.children:
        for search, steps in _parameters_by_search(child).items():
            carried.setdefault(search, []).extend(steps)
    return carried


__all__ = ["expected_tree", "parameter_differences"]
