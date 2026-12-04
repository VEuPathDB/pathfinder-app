"""Reconstruct an OperationalSpec from a strategy that already exists.

A site edit, a saved-strategy import and every thread whose checkpoint was
flushed own a strategy no spec describes. The persisted AST holds the searches
and the bound parameter values, so the spec is derived rather than re-asked.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import NamedTuple

from veupathdb.domain.strategy import StrategyStepNode
from veupathdb_mcp.catalog import ParameterInfo

from strategist.domain.strategy.analysis_binding import AnalysisBinding
from strategist.domain.strategy.operational_spec import (
    Criterion,
    CriterionRole,
    StructureNode,
)
from strategist.domain.strategy.step_words import StepWords
from strategist.domain.strategy.value_binding import bind_values

__all__ = [
    "Listed",
    "Sheets",
    "criterion_analysing",
]

Analyses = Mapping[str, AnalysisBinding]
Listed = Mapping[str, str]
# The parameters each search's sheet shows, by search name.
Sheets = Mapping[str, Sequence[ParameterInfo]]


class _Reading(NamedTuple):
    """What a hydration reads each node against, and the criteria it states."""

    seed_id: str
    criteria: list[Criterion]
    words: StepWords
    analyses: Analyses


def _structure_of(node: StrategyStepNode, reading: _Reading) -> StructureNode:
    kind = node.infer_kind()
    inputs = [_structure_of(child, reading) for child in node.inputs()]
    if kind == "combine":
        return StructureNode(
            kind="combine",
            operator=node.operator,
            colocation_params=node.colocation_params,
            inputs=inputs,
        )
    stated = Criterion(
        id=node.id,
        text=(
            reading.words.criterion_texts.get(node.id)
            or node.display_name
            or f"{node.search_name} step"
        ),
        answers=reading.words.answers.get(node.id, []),
        search_name=node.search_name,
        role=_role_of(node.id, kind, reading.seed_id),
        resolved_params=bind_values(node.parameters, "held", ()),
        rationale=reading.words.rationale_of(node.id, node.search_name),
        weight=node.wdk_weight,
    )
    binding = reading.analyses.get(node.id)
    if binding is not None:
        stated = criterion_analysing(stated, node.search_name, binding).model_copy(
            update={"text": binding.words}
        )
    reading.criteria.append(stated)
    if kind == "transform":
        return StructureNode(kind="transform", criterion_id=node.id, inputs=inputs)
    return StructureNode(kind="leaf", criterion_id=node.id)


def _role_of(node_id: str, kind: str, seed_id: str) -> CriterionRole:
    if kind == "transform":
        return "transform"
    if node_id == seed_id:
        return "seed"
    return "filter"


def criterion_analysing(
    criterion: Criterion, search_name: str, binding: AnalysisBinding
) -> Criterion:
    """The criterion stated by the analysis its step exports, and nothing else.

    The document lives on the binding, so no value of it is a parameter the
    criterion states, defaults, asks for or explains.
    """
    return criterion.model_copy(
        update={
            "search_name": search_name,
            "record_class": (
                criterion.record_class if search_name == criterion.search_name else None
            ),
            "saved_strategy_ref": None,
            "analysis": binding,
            "needs_analysis_on": None,
            "resolved_params": {},
            "measurements": [],
            "open_params": [],
            "alternatives": [],
            "result_count": None,
            "rationale": None,
        }
    )
