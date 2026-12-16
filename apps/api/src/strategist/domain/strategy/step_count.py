"""Count the steps a strategy runs: every search and transform, no combine."""

from __future__ import annotations

from collections.abc import Iterable

from veupathdb.domain.strategy import (
    StepKind,
    StrategyAst,
    StrategyStep,
    StrategyStepNode,
    walk,
)


def is_meaningful_step(node: StrategyStepNode) -> bool:
    """Whether ``node`` is a search or transform rather than a combine join."""
    return node.infer_kind() != "combine"


def tree_step_count(root: StrategyStepNode) -> int:
    """Count the searches and transforms in one step tree."""
    return sum(1 for node in walk(root) if is_meaningful_step(node))


def strategy_step_count(ast: StrategyAst) -> int:
    """Count every search and transform across ``ast``, including detached roots."""
    total = tree_step_count(ast.root)
    for detached in ast.detached_roots:
        total += tree_step_count(detached)
    return total


def step_objects_count(steps: Iterable[StrategyStep]) -> int:
    """Count the searches and transforms in an iterable of flattened steps."""
    return sum(1 for step in steps if step.kind is not StepKind.COMBINE)
