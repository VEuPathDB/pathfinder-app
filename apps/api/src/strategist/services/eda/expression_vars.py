"""Derive gene identifier, expression value, method, and format from a study."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from veupathdb.domain import (
    GENE_EXPRESSION_VALUE_IDS,
    VEUPATHDB_GENE_ID,
    entity_by_id,
    find_gene_entity,
)
from veupathdb.eda import EdaStudyDetail, EdaVariableSpec

RAW_COUNT_VALUE_IDS: frozenset[str] = frozenset(
    {
        "SEQUENCE_READ_COUNT",
        "SEQUENCE_READ_COUNT_SENSE",
        "SEQUENCE_READ_COUNT_ANTISENSE",
    }
)


@dataclass(frozen=True, slots=True)
class ExpressionInputs:
    """Resolved expression inputs and method derived from the study's variables."""

    identifier_variable: EdaVariableSpec
    value_variable: EdaVariableSpec
    method: Literal["DESeq", "limma"]
    data_format: Literal["rawCounts", "normalizedValues"]


def resolve_expression_inputs(
    study: EdaStudyDetail,
    *,
    value_variable_id: str | None = None,
) -> ExpressionInputs:
    """Derive identifier, measurement, DE method, and PCA format from ``study``.

    Requires an explicit ``value_variable_id`` when the gene entity declares
    more than one expression measurement (for example sense and antisense).
    """
    gene = find_gene_entity(study, subject="expression analysis")
    if gene.entity_id is None:
        raise ValueError(gene.error or f"Study {study.id} has no gene entity.")
    entity = entity_by_id(study.root_entity, gene.entity_id)
    if entity is None:
        msg = f"Study {study.id} does not declare entity {gene.entity_id}."
        raise ValueError(msg)
    candidates = sorted(
        variable.id
        for variable in entity.variables
        if variable.id in GENE_EXPRESSION_VALUE_IDS
    )
    if not candidates:
        msg = (
            f"Study {study.id} entity {gene.entity_id} declares no expression "
            f"measurement variable."
        )
        raise ValueError(msg)
    chosen = _pick_value_id(study.id, gene.entity_id, candidates, value_variable_id)
    is_raw = chosen in RAW_COUNT_VALUE_IDS
    return ExpressionInputs(
        identifier_variable=EdaVariableSpec(
            entity_id=gene.entity_id, variable_id=VEUPATHDB_GENE_ID
        ),
        value_variable=EdaVariableSpec(entity_id=gene.entity_id, variable_id=chosen),
        method="DESeq" if is_raw else "limma",
        data_format="rawCounts" if is_raw else "normalizedValues",
    )


def _pick_value_id(
    study_id: str,
    entity_id: str,
    candidates: list[str],
    requested: str | None,
) -> str:
    if requested is not None:
        if requested not in candidates:
            options = ", ".join(candidates)
            msg = (
                f"Variable {requested} is not an expression measurement on "
                f"{study_id} entity {entity_id}. Choose one of: {options}."
            )
            raise ValueError(msg)
        return requested
    if len(candidates) == 1:
        return candidates[0]
    options = ", ".join(candidates)
    msg = (
        f"Study {study_id} declares {len(candidates)} expression measurements: "
        f"{options}. Pass value_variable_id to choose one."
    )
    raise ValueError(msg)
