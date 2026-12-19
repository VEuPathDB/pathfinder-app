from __future__ import annotations

import pytest
from veupathdb.domain import SearchContext
from veupathdb.wdk import WDKSearch, WDKSearchResponse
from veupathdb_mcp.catalog import (
    COMPUTE_QUERY,
    SUBSET_QUERY,
    EdaBackedSearch,
    eda_backed_search,
)

from strategist.domain.strategy.analysis_binding import AnalysisKind
from strategist.services.eda import dataset_searches
from strategist.services.eda.compute import VolcanoThresholds
from strategist.services.eda.export import ExportReading
from strategist.services.eda.steps import eda_step_node, on_the_sites_own_search
from strategist.tests._support.eda_step_doubles import de_analysis, phenotype_subset
from strategist.tests._support.eda_subset_search_doubles import (
    PHENOTYPE_SUBSET_SEARCH,
    serve_plasmodb_subset_searches,
)


@pytest.fixture
def asked(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    return serve_plasmodb_subset_searches(monkeypatch)


async def test_a_subset_of_a_curated_study_runs_the_datasets_own_search(
    asked: list[str],
) -> None:
    del asked
    plan = eda_step_node(
        phenotype_subset(),
        dataset_id="DS_53f554ec6a",
        thresholds=None,
        reading=ExportReading(),
    )

    routed = await on_the_sites_own_search("plasmodb", plan)

    assert routed.node.search_name == PHENOTYPE_SUBSET_SEARCH
    assert routed.node.parameters == plan.node.parameters
    assert (routed.stamped.search_name, routed.stamped.kind) == (
        PHENOTYPE_SUBSET_SEARCH,
        AnalysisKind.SUBSET,
    )


async def test_a_study_the_site_has_no_search_for_keeps_the_generic_subset(
    asked: list[str],
) -> None:
    del asked
    detail = phenotype_subset().model_copy(update={"study_id": "DS_0000000000"})
    plan = eda_step_node(
        detail,
        dataset_id="DS_0000000000",
        thresholds=None,
        reading=ExportReading(),
    )

    routed = await on_the_sites_own_search("plasmodb", plan)

    assert routed.node.search_name == SUBSET_QUERY


async def test_a_volcano_export_with_no_curated_search_keeps_the_compute_search(
    asked: list[str],
) -> None:
    del asked
    plan = eda_step_node(
        de_analysis(filters=[], with_computation=True),
        dataset_id="DS_e973eadd57",
        thresholds=VolcanoThresholds(
            effect_size_threshold=1.0,
            significance_threshold=0.05,
            effect_direction="upAndDown",
        ),
        reading=ExportReading(),
    )

    routed = await on_the_sites_own_search("plasmodb", plan)

    assert routed.node.search_name == COMPUTE_QUERY


async def test_a_curated_volcano_export_runs_the_datasets_own_compute_search(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    search_name = "GenesByRNASeqpberANKA_Caldelari_DESeq"
    curated_compute = WDKSearch.model_validate(
        {
            "urlSegment": search_name,
            "fullName": "TranscriptRecordClasses.TranscriptRecordClass." + search_name,
            "queryName": search_name,
            "displayName": "DE",
            "shortDisplayName": "DE",
            "outputRecordClassName": "TranscriptRecordClasses.TranscriptRecordClass",
            "properties": {"edaNotebookType": ["differentialexpression"]},
            "paramNames": ["eda_dataset_id", "eda_analysis_spec"],
            "parameters": [
                {
                    "name": "eda_dataset_id",
                    "type": "string",
                    "displayName": "Dataset",
                    "initialDisplayValue": "DS_67483bf778",
                    "isVisible": False,
                    "allowEmptyValue": False,
                    "isReadOnly": False,
                },
                {
                    "name": "eda_analysis_spec",
                    "type": "string",
                    "displayName": "Spec",
                    "initialDisplayValue": "",
                    "isVisible": False,
                    "allowEmptyValue": True,
                    "isReadOnly": False,
                },
            ],
        }
    )

    async def listed(site_id: str) -> list[EdaBackedSearch]:
        del site_id
        found = eda_backed_search(curated_compute)
        assert found is not None
        return [found]

    class _Defs:
        async def get_search_details(self, ctx: SearchContext) -> WDKSearchResponse:
            assert ctx.search_name == search_name
            return WDKSearchResponse.model_validate(
                {
                    "searchData": curated_compute.model_dump(
                        by_alias=True, mode="json"
                    ),
                    "validation": {"level": "DISPLAYABLE", "isValid": True},
                }
            )

    monkeypatch.setattr(dataset_searches, "list_eda_backed", listed)
    monkeypatch.setattr(dataset_searches, "get_discovery_service", _Defs)

    plan = eda_step_node(
        de_analysis(filters=[], with_computation=True),
        dataset_id="DS_67483bf778",
        thresholds=VolcanoThresholds(
            effect_size_threshold=1.0,
            significance_threshold=0.05,
            effect_direction="upAndDown",
        ),
        reading=ExportReading(),
    )

    routed = await on_the_sites_own_search("plasmodb", plan)

    assert routed.node.search_name == search_name
    assert (routed.stamped.search_name, routed.stamped.kind) == (
        search_name,
        AnalysisKind.COMPUTE,
    )
