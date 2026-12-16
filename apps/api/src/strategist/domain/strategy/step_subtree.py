"""Pure step-subtree serialization and prompt description helpers."""

from __future__ import annotations

from collections.abc import Sequence

from veupathdb.domain.parameters import to_wire
from veupathdb.domain.strategy import (
    StepKind,
    StrategyStep,
    StrategyStepNode,
    rebuild_tree,
    subtree_ids,
)

from strategist.domain.strategy.combine_naming import step_label
from strategist.domain.strategy.session import StrategyGraph
from strategist.domain.strategy.shown_parameters import INPUT_PARAM_KINDS
from strategist.domain.strategy.value_binding import plain_value

_HIDDEN_PROMPT_PARAMS = frozenset({"eda_dataset_id", "eda_analysis_spec"})


def _serialize_edges(node: StrategyStepNode, out: dict[str, object]) -> None:
    if node.operator is not None:
        out["operator"] = node.operator.value
    if node.colocation_params is not None:
        out["colocationParams"] = node.colocation_params.model_dump(
            by_alias=True, exclude_none=True, mode="json"
        )
    if node.filters:
        out["filters"] = [
            flt.model_dump(by_alias=True, exclude_none=True, mode="json")
            for flt in node.filters
        ]
    if node.wdk_weight is not None:
        out["wdkWeight"] = node.wdk_weight
    if node.primary_input is not None:
        out["primaryInput"] = _serialize_node(node.primary_input)
    if node.secondary_input is not None:
        out["secondaryInput"] = _serialize_node(node.secondary_input)


def _serialize_node(
    node: StrategyStepNode, *, record_type: str | None = None
) -> dict[str, object]:
    out: dict[str, object] = {"id": node.id}
    if node.display_name is not None:
        out["displayName"] = node.display_name
    if node.search_name:
        out["searchName"] = node.search_name
    if record_type is not None:
        out["recordType"] = record_type
    if node.parameters:
        out["parameters"] = {
            name: to_wire(value) for name, value in node.parameters.items()
        }
    _serialize_edges(node, out)
    return out


def serialize_step_subtree(
    graph: StrategyGraph, root_step_id: str
) -> dict[str, object]:
    """Serialize a step and its feeding subtree to a JSON-safe WDK-aligned dict."""
    if root_step_id not in graph.steps:
        raise KeyError(root_step_id)
    tree = rebuild_tree(root_step_id, graph.steps)
    return _serialize_node(tree, record_type=graph.record_type)


def _step_summary_line(step: StrategyStep) -> str:
    label = step_label(step)
    details: list[str] = []
    if step.kind is not StepKind.COMBINE and step.search_name:
        details.append(f"search `{step.search_name}`")
    if step.operator is not None:
        details.append(f"operator `{step.operator.value}`")
    params = [
        f"{name}={plain_value(val)}"
        for name, val in step.parameters.items()
        if val.type not in INPUT_PARAM_KINDS and name not in _HIDDEN_PROMPT_PARAMS
    ]
    if params:
        details.append("params: " + ", ".join(params))
    suffix = f" ({'; '.join(details)})" if details else ""
    return f"- `{step.id}`: {label}{suffix}"


def describe_focused_step(graph: StrategyGraph, root_step_id: str) -> str | None:
    """Summarize a user-selected step or substrategy for the pinned system prompt."""
    root = graph.steps.get(root_step_id)
    if root is None:
        return None
    ids = subtree_ids(root_step_id, graph.steps)
    lines = [_step_summary_line(root)]
    if len(ids) > 1:
        lines.append("Substrategy steps (leaf to root):")
        for sid in ids:
            step = graph.steps.get(sid)
            if step is not None:
                lines.append("  " + _step_summary_line(step))
    return "\n".join(lines)


def describe_focused_steps(graph: StrategyGraph, step_ids: Sequence[str]) -> str | None:
    """Summarize one or more selected steps for the pinned system prompt."""
    sections = [
        summary
        for step_id in dict.fromkeys(step_ids)
        if (summary := describe_focused_step(graph, step_id)) is not None
    ]
    if not sections:
        return None
    return "\n\n".join(sections)
