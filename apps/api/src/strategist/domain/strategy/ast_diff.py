"""What changed between two persisted states of one strategy.

A step keeps its id across a write, so the comparison is by step id: a step
present in both is compared setting by setting, and one present in only
one of them was added or removed.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict
from veupathdb.domain.strategy import (
    StrategyAst,
    StrategyStepNode,
    walk,
)

from strategist.domain.strategy.expression_handles import stated_text

__all__ = [
    "StepSummary",
    "nodes_of",
]


class StepSummary(BaseModel):
    """A step named by its id and the label the user reads."""

    model_config = ConfigDict(frozen=True)

    step_id: str
    label: str


def nodes_of(ast: StrategyAst | None) -> dict[str, StrategyStepNode]:
    """Every step of a tree by id, the detached components included."""
    if ast is None:
        return {}
    walked = list(walk(ast.root))
    for detached in ast.detached_roots:
        walked.extend(walk(detached))
    return {node.id: node for node in walked}


def _stated(node: StrategyStepNode, name: str) -> str | None:
    value = node.parameters.get(name)
    return None if value is None else stated_text(name, value)


def _summary(node: StrategyStepNode) -> StepSummary:
    return StepSummary(step_id=node.id, label=node.display_label)
