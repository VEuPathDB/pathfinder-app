"""The step tree a spec converts to, each step under its criterion's id."""

from __future__ import annotations

from veupathdb.domain.strategy import COMBINE_SEARCH_NAME, StrategyStepNode

from strategist.domain.strategy.combine_naming import combine_display_name
from strategist.domain.strategy.combine_order import flat_join
from strategist.domain.strategy.operational_spec import (
    Criterion,
    OperationalSpec,
    StructureNode,
)
from strategist.domain.strategy.step_naming import criterion_title


def build_step_tree(spec: OperationalSpec) -> StrategyStepNode:
    if spec.structure is None:
        msg = "spec has no structure"
        raise ValueError(msg)
    by_id = {c.id: c for c in spec.criteria}
    return _node_to_step(spec.structure.root, by_id)


def _node_for(criterion: Criterion) -> StrategyStepNode:
    return StrategyStepNode(
        id=criterion.id,
        search_name=criterion.search_name,
        parameters=criterion.param_values,
        display_name=criterion_title(criterion).name,
        wdk_weight=criterion.weight,
    )


def _node_to_step(node: StructureNode, by_id: dict[str, Criterion]) -> StrategyStepNode:
    if node.kind == "leaf":
        crit = by_id.get(node.named_criterion)
        if crit is None or not crit.bound:
            msg = f"criterion {node.named_criterion!r} is missing or unbound"
            raise ValueError(msg)
        return _node_for(crit)
    operator = node.combine_operator
    combined = _node_to_step(node.inputs[0], by_id)
    for extra in node.inputs[1:]:
        right = _node_to_step(extra, by_id)
        join = flat_join(
            combined,
            right,
            operator,
            left_nests=combined.primary_input is not None,
            right_nests=right.primary_input is not None,
        )
        combined = StrategyStepNode(
            search_name=COMBINE_SEARCH_NAME,
            operator=join.operator,
            display_name=combine_display_name(join.operator),
            primary_input=join.primary,
            secondary_input=join.secondary,
        )
    return combined
