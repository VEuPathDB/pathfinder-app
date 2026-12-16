"""Visible step parameters resolved against the site's published sheets."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Final

from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict
from veupathdb.domain.parameters import (
    PHYLETIC_EXPRESSION_PARAM,
    ParamValue,
    PhyleticExpression,
    PhyleticTree,
    summarize_expression,
    to_wire,
)
from veupathdb.domain.strategy import StepKind, StrategyStep, StrategyStepNode
from veupathdb_mcp.catalog import ParameterInfo

from strategist.domain.strategy.step_rationale import AnalysisRationale, StepRationale
from strategist.domain.strategy.value_binding import filter_words, plain_value
from strategist.domain.strategy.value_label import value_label
from strategist.domain.strategy.value_text import summarize_list_value

type Sheets = Mapping[str, Sequence[ParameterInfo]]

INPUT_PARAM_KINDS: Final = frozenset({"input-step", "input-dataset", "held"})
_HIDDEN_STEP_PARAMS: Final = frozenset({"eda_dataset_id", "eda_analysis_spec"})


class ShownParameter(CamelModel):
    """One user-facing step setting with its WDK display name and label."""

    model_config = ConfigDict(frozen=True)

    name: str
    value: str


class StepParameterLabels:
    """Resolve visible parameter display names and formatted values against a sheet."""

    def __init__(
        self, node: StrategyStepNode, sheets: Sheets, tree: PhyleticTree | None
    ) -> None:
        self.tree = tree
        self.sheet = list(sheets.get(node.search_name, ()))
        self.infos = {info.name: info for info in self.sheet}
        self.shown = {
            name: value
            for name, value in node.parameters.items()
            if value.type not in INPUT_PARAM_KINDS
        }

    def shown_in_order(self, names: set[str]) -> list[str]:
        listed = [info.name for info in self.sheet if info.name in names]
        return [
            name
            for name in [*listed, *sorted(names - set(listed))]
            if self._visible(name)
        ]

    def _visible(self, name: str) -> bool:
        if name in _HIDDEN_STEP_PARAMS:
            return False
        info = self.infos.get(name)
        return info is None or (info.is_visible and not info.site_set)

    def name(self, name: str) -> str:
        info = self.infos.get(name)
        return name if info is None else info.display_name

    def value(self, name: str) -> str | None:
        value: ParamValue | None = self.shown.get(name)
        if value is None:
            return None
        if name == PHYLETIC_EXPRESSION_PARAM and self.tree is not None:
            parsed = PhyleticExpression.parse(to_wire(value))
            return summarize_expression(parsed, self.tree)
        info = self.infos.get(name)
        if info is not None and value.type == "filter":
            result = filter_words(value, info)
        else:
            label = "" if info is None else value_label(value, info, self.sheet)
            result = label or plain_value(value)
        if not result or result.strip().casefold() == "n/a":
            return None
        return summarize_list_value(result)


def shown_parameters_of(
    step: StrategyStep,
    sheets: Sheets | None,
    *,
    rationale: StepRationale | None = None,
    tree: PhyleticTree | None = None,
) -> list[ShownParameter] | None:
    """User-facing settings for a step, or ``None`` when no sheet is resolved."""
    if isinstance(rationale, AnalysisRationale):
        return [ShownParameter(name="Analysis", value=rationale.reason)]
    if sheets is None or step.kind is StepKind.COMBINE or not step.search_name:
        return None
    sheet = sheets.get(step.search_name)
    if not sheet:
        return None
    node = StrategyStepNode(
        id=step.id,
        search_name=step.search_name,
        display_name=step.display_name,
        parameters=step.parameters,
    )
    labels = StepParameterLabels(node, sheets, tree)
    return [
        ShownParameter(name=labels.name(name), value=val)
        for name in labels.shown_in_order(set(node.parameters))
        if (val := labels.value(name))
    ]


__all__ = [
    "INPUT_PARAM_KINDS",
    "Sheets",
    "ShownParameter",
    "StepParameterLabels",
    "shown_parameters_of",
]
