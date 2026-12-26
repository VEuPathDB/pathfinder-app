"""Structured, biologist-readable step descriptions for strategy checks."""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Literal

from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict, Field
from veupathdb.domain.strategy import CombineOp, StrategyStep

from strategist.domain.count_words import counted_records
from strategist.domain.strategy.session import StrategyGraph

type CheckedStepKind = Literal["search", "combine", "gene_list"]

_HIDDEN_PARAMS = frozenset({"ds_gene_ids"})
_GENE_LIST_SEARCH = "GeneByLocusTag"


class CheckedStep(CamelModel):
    """One step summarized for human display without internal WDK identifiers."""

    model_config = ConfigDict(frozen=True)

    label: str
    kind: CheckedStepKind
    search_name: str | None = None
    search_display_name: str | None = None
    operator: CombineOp | None = None
    input_labels: list[str] = Field(default_factory=list)
    parameters: dict[str, str] = Field(default_factory=dict)
    count_text: str


def ordered_steps(graph: StrategyGraph) -> list[StrategyStep]:
    """Return every rooted step in deterministic tree order."""
    roots = [step_id for step_id in graph.steps if step_id in graph.roots]
    return [step for root in roots for step in graph.steps_in_tree_order(root)]


def _format_param_value(decoded: object) -> str:
    if isinstance(decoded, list):
        items = [str(item).strip() for item in decoded if item is not None]
        return ", ".join(item for item in items if item)
    if isinstance(decoded, dict):
        return json.dumps(decoded) if decoded else ""
    if decoded is None:
        return ""
    return str(decoded).strip()


def _formatted_params(step: StrategyStep) -> dict[str, str]:
    formatted: dict[str, str] = {}
    for key, value in step.parameters.items():
        if key in _HIDDEN_PARAMS:
            continue
        rendered = _format_param_value(value.to_decoded())
        if rendered:
            formatted[key] = rendered
    return formatted


def _is_gene_list_step(step: StrategyStep) -> bool:
    return (
        step.search_name == _GENE_LIST_SEARCH
        or set(step.parameters.keys()) == _HIDDEN_PARAMS
        or step.id.startswith("gene_list_")
    )


def checked_steps(
    graph: StrategyGraph | None,
    counts: Mapping[str, int | None],
    *,
    search_names: Mapping[str, str] | None = None,
) -> list[CheckedStep]:
    """Build display-ready step rows aligned with ``strategy_lines`` ordering."""
    if graph is None:
        return []
    names = search_names or {}
    rows: list[CheckedStep] = []
    for step in ordered_steps(graph):
        count = counts.get(step.id)
        count_text = (
            "Not counted"
            if count is None
            else counted_records(count, graph.record_type)
        )
        if step.operator is not None:
            input_labels = [
                graph.steps[input_id].display_label
                for input_id in step.input_ids()
                if input_id in graph.steps
            ]
            rows.append(
                CheckedStep(
                    label=step.display_label,
                    kind="combine",
                    operator=step.operator,
                    input_labels=input_labels,
                    count_text=count_text,
                )
            )
            continue
        if _is_gene_list_step(step):
            rows.append(
                CheckedStep(
                    label=step.display_label,
                    kind="gene_list",
                    search_name=step.search_name,
                    count_text=count_text,
                )
            )
            continue
        display_name = (
            names.get(step.search_name) if step.search_name is not None else None
        )
        rows.append(
            CheckedStep(
                label=step.display_label,
                kind="search",
                search_name=step.search_name,
                search_display_name=display_name,
                parameters=_formatted_params(step),
                count_text=count_text,
            )
        )
    return rows


__all__ = ["CheckedStep", "CheckedStepKind", "checked_steps", "ordered_steps"]
