from __future__ import annotations

import pytest
from veupathdb.eda import EdaFilter, EdaNumberSetFilter, EdaStringSetFilter

from strategist.services.eda.compute import VolcanoThresholds
from strategist.services.eda.export import ExportReading
from strategist.services.eda.steps import eda_step_node
from strategist.tests._support.eda_step_doubles import (
    DE_DATASET,
    de_analysis,
    sample_filter,
)

_CUT = VolcanoThresholds(
    effect_size_threshold=1.0, significance_threshold=0.05, effect_direction="upOnly"
)


def _digest(thresholds: VolcanoThresholds | None = _CUT, **changed: object) -> str:
    analysis = de_analysis(filters=[sample_filter()], with_computation=True)
    plan = eda_step_node(
        analysis.model_copy(update=changed),
        dataset_id=DE_DATASET,
        thresholds=thresholds,
        reading=ExportReading(),
    )
    return plan.gene_digest


@pytest.mark.parametrize(
    "thresholds",
    [
        _CUT.model_copy(update={"effect_size_threshold": 2.0}),
        _CUT.model_copy(update={"significance_threshold": 0.01}),
        _CUT.model_copy(update={"effect_direction": "downOnly"}),
        None,
    ],
)
def test_another_cut_is_another_digest(thresholds: VolcanoThresholds | None) -> None:
    assert _digest(thresholds) != _digest()


def test_a_renamed_analysis_keeps_its_digest() -> None:
    assert _digest(display_name="renamed", description="notes") == _digest()


def _filtered(*filters: EdaFilter) -> str:
    plan = eda_step_node(
        de_analysis(filters=list(filters)),
        dataset_id=DE_DATASET,
        thresholds=None,
        reading=ExportReading(),
    )
    return plan.gene_digest


def _temperature(*values: str) -> EdaStringSetFilter:
    return sample_filter().model_copy(update={"string_set": list(values)})


def _reads(*values: float) -> EdaNumberSetFilter:
    return EdaNumberSetFilter(
        entity_id="gene", variable_id="sense_reads", number_set=list(values)
    )


def test_the_same_filters_in_another_order_keep_the_digest() -> None:
    assert _filtered(_temperature("febrile", "normal"), _reads(1.0, 5.0)) == (
        _filtered(_reads(5.0, 1.0), _temperature("normal", "febrile"))
    )


def test_another_value_is_another_digest() -> None:
    assert _filtered(_temperature("febrile")) != _filtered(_temperature("normal"))
