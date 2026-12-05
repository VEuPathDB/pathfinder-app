"""What changed between two persisted states of one strategy.

A step keeps its id across a write, so the comparison is by step id: a step
present in both is compared setting by setting, and one present in only
one of them was added or removed.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict
from veupathdb import JSONObject
from veupathdb.domain.strategy import (
    StrategyAst,
    StrategyStepNode,
    walk,
)

__all__ = [
    "StepDiff",
    "StepMark",
    "nodes_of",
    "removed_nodes",
    "step_diffs",
]


class StepMark(StrEnum):
    ADDED = "added"
    CHANGED = "changed"
    REWIRED = "rewired"
    KEPT = "kept"


class StepDiff(BaseModel):
    model_config = ConfigDict(frozen=True)

    node: StrategyStepNode
    mark: StepMark
    was: StrategyStepNode | None = None

    def moved_parameters(self) -> list[str]:
        was, node = self.was, self.node
        if was is None:
            return []
        names = sorted({*was.parameters, *node.parameters})
        return [n for n in names if was.parameters.get(n) != node.parameters.get(n)]


def nodes_of(ast: StrategyAst | None) -> dict[str, StrategyStepNode]:
    """Every step of a tree by id, the detached components included."""
    if ast is None:
        return {}
    walked = list(walk(ast.root))
    for detached in ast.detached_roots:
        walked.extend(walk(detached))
    return {node.id: node for node in walked}


def _settings(node: StrategyStepNode) -> JSONObject:
    return node.model_dump(
        mode="json",
        exclude={"primary_input", "secondary_input", "display_name", "id"},
    )


def _mark(was: StrategyStepNode | None, node: StrategyStepNode) -> StepMark:
    if was is None:
        return StepMark.ADDED
    if _settings(was) != _settings(node):
        return StepMark.CHANGED
    if was.input_ids() != node.input_ids():
        return StepMark.REWIRED
    return StepMark.KEPT


def step_diffs(before: StrategyAst | None, after: StrategyAst | None) -> list[StepDiff]:
    was = nodes_of(before)
    return [
        StepDiff(node=node, mark=_mark(was.get(step_id), node), was=was.get(step_id))
        for step_id, node in nodes_of(after).items()
    ]


def removed_nodes(
    before: StrategyAst | None, after: StrategyAst | None
) -> list[StrategyStepNode]:
    now = nodes_of(after)
    return [node for step_id, node in nodes_of(before).items() if step_id not in now]
