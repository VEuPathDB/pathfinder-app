"""Guardrails against materialized draft trees that blow up by cloning subtrees."""

from __future__ import annotations

from veupathdb.domain.strategy import StrategyStepNode

_MAX_CLONED_STEPS = 5


def duplicated_subtree_commit_reason(handle: str, tree: StrategyStepNode) -> str | None:
    """Reject a committed tree whose unfactored combines force excessive cloning."""
    total_steps = 0
    clone_count = 0
    cloned_roots: list[str] = []

    def _visit(node: StrategyStepNode, *, parent_is_clone: bool) -> None:
        nonlocal total_steps, clone_count
        total_steps += 1
        is_clone = "_copy_" in node.id
        if is_clone:
            clone_count += 1
            if not parent_is_clone:
                base = node.id.split("_copy_", 1)[0]
                if base not in cloned_roots:
                    cloned_roots.append(base)
        for child in (node.primary_input, node.secondary_input):
            if child is not None:
                _visit(child, parent_is_clone=is_clone)

    _visit(tree, parent_is_clone=False)
    if clone_count <= _MAX_CLONED_STEPS:
        return None
    joined = ", ".join(cloned_roots[:5])
    return (
        f"Cannot commit draft '{handle}': it materializes {total_steps} steps "
        f"({clone_count} cloned step(s) from reusing {joined}). Site strategies are "
        f"strict trees, so shared filters placed inside multiple UNION branches get "
        f"duplicated and can time out. Factor shared filters outside the union "
        f"(e.g. A & (B1 | B2) & C instead of (A & B1 & C) | (A & B2 & C)) and "
        f"commit the factored draft instead."
    )
