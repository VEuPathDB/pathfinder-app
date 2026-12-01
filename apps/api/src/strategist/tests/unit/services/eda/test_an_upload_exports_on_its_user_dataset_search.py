"""An export of the researcher's own upload runs the site's user-dataset search
of the upload's type; a curated study keeps the generic export."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest
from veupathdb.domain.parameters import SinglePickValue
from veupathdb_mcp.catalog import COMPUTE_QUERY

from strategist.domain.strategy.analysis_binding import AnalysisKind
from strategist.services.eda.compute import VolcanoThresholds
from strategist.services.eda.export import ExportReading
from strategist.services.eda.steps import eda_step_node, on_the_sites_own_search
from strategist.tests._support.eda_step_doubles import de_analysis
from strategist.tests._support.user_dataset_doubles import (
    UPLOAD_DATASET,
    wire_plasmodb_uploads,
)

_CUT = VolcanoThresholds(
    effect_size_threshold=5.0, significance_threshold=1e-10, effect_direction="upOnly"
)


@pytest.fixture
def plasmodb(monkeypatch: pytest.MonkeyPatch) -> AsyncMock:
    return wire_plasmodb_uploads(monkeypatch)


@pytest.mark.asyncio
async def test_a_volcano_export_of_an_upload_runs_the_deseq_user_dataset_search(
    plasmodb: AsyncMock,
) -> None:
    del plasmodb
    plan = eda_step_node(
        de_analysis(filters=[], with_computation=True),
        dataset_id=UPLOAD_DATASET,
        thresholds=_CUT,
        reading=ExportReading(),
    )

    routed = await on_the_sites_own_search("plasmodb", plan)

    assert routed.node.search_name == "GenesByDESeqUserDataset"
    assert routed.node.parameters == {
        "eda_dataset_id": SinglePickValue(value=UPLOAD_DATASET),
        "eda_analysis_spec": plan.node.parameters["eda_analysis_spec"],
    }
    assert routed.binding.step_parameters == routed.node.parameters
    assert routed.stamped.search_name == "GenesByDESeqUserDataset"
    assert routed.stamped.kind is AnalysisKind.COMPUTE
    assert routed.binding.effect_size_threshold == 5.0


@pytest.mark.asyncio
async def test_a_curated_study_keeps_the_generic_export_and_reads_no_uploads(
    plasmodb: AsyncMock,
) -> None:
    plan = eda_step_node(
        de_analysis(filters=[], with_computation=True),
        dataset_id="DS_e973eadd57",
        thresholds=_CUT,
        reading=ExportReading(),
    )

    routed = await on_the_sites_own_search("plasmodb", plan)

    assert routed.node.search_name == COMPUTE_QUERY
    plasmodb.assert_not_awaited()
