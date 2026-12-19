"""Expression input derivation for differential expression and PCA."""

from __future__ import annotations

import pytest
from veupathdb.eda import EdaStudyDetail

from strategist.services.eda.expression_vars import resolve_expression_inputs
from strategist.tests._support.eda_wire import fixture


def _study_with_values(value_ids: list[str]) -> EdaStudyDetail:
    raw = fixture("study_detail_de")["study"]
    counts_entity = raw["rootEntity"]["children"][0]
    counts_entity["variables"] = [
        v for v in counts_entity["variables"] if v["id"] == "VEUPATHDB_GENE_ID"
    ] + [
        {
            "id": vid,
            "displayName": vid,
            "providerLabel": vid,
            "type": "number",
            "dataShape": "continuous",
            "isMultiValued": False,
            "distinctValuesCount": 100,
        }
        for vid in value_ids
    ]
    return EdaStudyDetail.model_validate(raw)


def test_unique_raw_count_derives_deseq_and_raw_counts() -> None:
    resolved = resolve_expression_inputs(_study_with_values(["SEQUENCE_READ_COUNT"]))
    assert resolved.identifier_variable.variable_id == "VEUPATHDB_GENE_ID"
    assert resolved.value_variable.variable_id == "SEQUENCE_READ_COUNT"
    assert resolved.method == "DESeq"
    assert resolved.data_format == "rawCounts"


def test_unique_normalized_expression_derives_limma_and_normalized_values() -> None:
    resolved = resolve_expression_inputs(_study_with_values(["NORMALIZED_EXPRESSION"]))
    assert resolved.value_variable.variable_id == "NORMALIZED_EXPRESSION"
    assert resolved.method == "limma"
    assert resolved.data_format == "normalizedValues"


def test_ambiguous_expression_measurements_require_explicit_selection() -> None:
    study = _study_with_values(
        ["SEQUENCE_READ_COUNT_SENSE", "SEQUENCE_READ_COUNT_ANTISENSE"]
    )
    with pytest.raises(ValueError, match="SEQUENCE_READ_COUNT_ANTISENSE"):
        resolve_expression_inputs(study)
    chosen = resolve_expression_inputs(
        study, value_variable_id="SEQUENCE_READ_COUNT_SENSE"
    )
    assert chosen.value_variable.variable_id == "SEQUENCE_READ_COUNT_SENSE"
    assert chosen.method == "DESeq"


def test_unknown_value_variable_id_names_valid_options() -> None:
    study = _study_with_values(["SEQUENCE_READ_COUNT_SENSE"])
    with pytest.raises(ValueError, match="SEQUENCE_READ_COUNT_SENSE"):
        resolve_expression_inputs(study, value_variable_id="BAD_VAR")
