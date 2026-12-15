"""The chunks the EDA tools put on their returns, and when the card repeats."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any
from uuid import uuid4

import pytest
from pydantic import ValidationError
from pydantic_ai.ui.vercel_ai.response_types import DataChunk
from veupathdb.domain import walk_entities
from veupathdb.eda import (
    EdaDistributionResponse,
    EdaFilter,
    EdaStudyDetail,
)

from strategist.ai.graph.state import PipelineState
from strategist.ai.tools.standalone.eda_stream_parts import (
    analysis_state_chunks_if_changed,
    eda_analysis_state_chunk,
    eda_subset_preview_chunk,
    eda_viz_chunk,
)
from strategist.domain.eda_parts import (
    EdaAnalysisState,
    EdaComparison,
    EdaEntityCount,
    EdaVizPart,
)
from strategist.services.eda import binding
from strategist.services.eda.authoring import SubsetPreview
from strategist.services.eda.compute import VolcanoPoint, VolcanoView
from strategist.services.eda.description import permission_facts
from strategist.tests._support.eda_doubles import (
    ANALYSIS_ID,
    SPECIES_VARIABLE,
    analysis_detail,
    phenotype_study,
)
from strategist.tests._support.eda_wire import (
    PHENOTYPE_DATASET,
    PHENOTYPE_ENTITY,
    fixture,
)


async def _entity_counts(
    _site: str, *, study: EdaStudyDetail, filters: Sequence[EdaFilter]
) -> list[EdaEntityCount]:
    """The recorded phenotype pair, for every entity the study declares."""
    del filters
    return [
        EdaEntityCount(
            entity_id=entity.id,
            entity_display_name=entity.display_name,
            count=4011,
            unfiltered_count=4279,
        )
        for entity in walk_entities(study.root_entity)
    ]


def _counts(count: int) -> list[EdaEntityCount]:
    return [
        EdaEntityCount(
            entity_id="GENE_PHENOTYPE_DATA_ENTITY",
            entity_display_name="Gene",
            count=count,
            unfiltered_count=5000,
        )
    ]


def _state(
    *,
    num_computations: int = 0,
    entity_counts: list[EdaEntityCount] | None = None,
) -> EdaAnalysisState:
    return EdaAnalysisState(
        site_id="plasmodb",
        dataset_id="DS_1",
        study_id="STUDY_1",
        analysis_id="AN_1",
        revision=None,
        study_display_name="Febrile versus normal heat-shock expression",
        display_name="Heat shock",
        num_filters=0,
        num_computations=num_computations,
        filters=[],
        filter_summaries=[],
        entity_counts=entity_counts if entity_counts is not None else [],
        can_export_rows=True,
    )


def _pipeline() -> PipelineState:
    return PipelineState(
        conversation_id=uuid4(),
        user_id=uuid4(),
        site_id="plasmodb",
        mode="build",
    )


def test_an_unchanged_state_emits_no_second_card() -> None:
    pipeline = _pipeline()
    first = analysis_state_chunks_if_changed(_state(), domain=pipeline.domain)
    second = analysis_state_chunks_if_changed(_state(), domain=pipeline.domain)
    assert len(first) == 1
    assert second == []


def test_a_changed_state_emits_again() -> None:
    pipeline = _pipeline()
    analysis_state_chunks_if_changed(_state(), domain=pipeline.domain)
    changed = analysis_state_chunks_if_changed(
        _state(num_computations=1), domain=pipeline.domain
    )
    assert len(changed) == 1


def test_the_card_reconciles_by_its_analysis_id() -> None:
    pipeline = _pipeline()
    (chunk,) = analysis_state_chunks_if_changed(_state(), domain=pipeline.domain)
    assert chunk.id == "AN_1"


def test_a_changed_subset_count_emits_again() -> None:
    """The counts are part of the state the card shows, so they re-emit it."""
    pipeline = _pipeline()
    analysis_state_chunks_if_changed(
        _state(entity_counts=_counts(120)), domain=pipeline.domain
    )
    changed = analysis_state_chunks_if_changed(
        _state(entity_counts=_counts(96)), domain=pipeline.domain
    )

    assert len(changed) == 1
    facts = pipeline.domain.eda_analysis
    assert facts is not None
    assert [c.count for c in facts.entity_counts] == [96]


def _preview(
    *,
    count: int,
    distribution: EdaDistributionResponse | None,
    note: str | None = None,
) -> SubsetPreview:
    return SubsetPreview(
        entity_id=PHENOTYPE_ENTITY,
        entity_display_name="Gene phenotype",
        entity_display_name_plural="Gene phenotypes",
        count=count,
        unfiltered_count=4279,
        distribution=distribution,
        distribution_note=note,
    )


def _subset_chunk(preview: SubsetPreview, **kwargs: Any) -> DataChunk:
    return eda_subset_preview_chunk(
        dataset_id=PHENOTYPE_DATASET,
        analysis_id=ANALYSIS_ID,
        preview=preview,
        variable_id=kwargs.pop("variable_id", None),
        variable_display_name=kwargs.pop("variable_display_name", ""),
        is_multi_valued=kwargs.pop("is_multi_valued", False),
        **kwargs,
    )


def _categorical() -> EdaDistributionResponse:
    return EdaDistributionResponse.model_validate(fixture("distribution_categorical"))


def test_the_subset_preview_chunk_converts_a_histogram_to_a_series() -> None:
    chunk = _subset_chunk(
        _preview(count=4011, distribution=_categorical()),
        variable_id=SPECIES_VARIABLE,
        variable_display_name="Species",
        is_multi_valued=True,
    )
    assert chunk.type == "data-eda.subset-preview"
    counts = chunk.data["entityCounts"]
    assert counts[0]["count"] == 4011
    assert counts[0]["unfilteredCount"] == 4279
    assert counts[0]["entityDisplayName"] == "Gene phenotype"
    series = chunk.data["distribution"]
    assert series["labels"] == ["P. berghei", "P. falciparum", "P. yoelii"]
    assert series["values"] == [4011.0, 4130.0, 268.0]
    assert series["isMultiValued"] is True
    assert series["numVarValues"] == 8409
    assert series["subsetSize"] == 4279


def test_the_subset_preview_chunk_carries_the_caption_the_model_wrote() -> None:
    chunk = _subset_chunk(
        _preview(count=4011, distribution=None),
        caption="Species of the 4,011 phenotyped genes the filters keep",
    )
    assert chunk.data["caption"] == (
        "Species of the 4,011 phenotyped genes the filters keep"
    )


def test_the_subset_preview_chunk_leaves_the_caption_empty_when_unset() -> None:
    chunk = _subset_chunk(_preview(count=4011, distribution=None))
    assert chunk.data["caption"] == ""


def test_the_subset_preview_chunk_omits_the_series_when_there_is_none() -> None:
    note = "Variable VAR_x is continuous and declares no binWidth."
    chunk = _subset_chunk(_preview(count=4011, distribution=None, note=note))
    assert chunk.data["distribution"] is None
    assert chunk.data["distributionNote"] == note


def _point(index: int, *, retained: bool, effect: float = 2.0) -> VolcanoPoint:
    return VolcanoPoint(
        point_id=f"PF3D7_{index:07d}",
        effect_size=effect if retained else 0.1,
        p_value=0.001,
        adjusted_p_value=0.01,
        retained=retained,
    )


def _view(
    points: list[VolcanoPoint], *, total_points: int | None = None
) -> VolcanoView:
    kept = [point for point in points if point.retained]
    return VolcanoView(
        effect_size_label="log2(Fold Change)",
        total_points=len(points) if total_points is None else total_points,
        retained_up_ids=[p.point_id for p in kept if p.effect_size > 0],
        retained_down_ids=[p.point_id for p in kept if p.effect_size < 0],
        points=points,
    )


def _viz_chunk(
    *,
    view: VolcanoView,
    effect_direction: str = "upAndDown",
    caption: str | None = None,
    comparison: EdaComparison | None = None,
) -> DataChunk:
    return eda_viz_chunk(
        dataset_id="DS_e973eadd57",
        analysis_id=ANALYSIS_ID,
        effect_size_threshold=1.0,
        significance_threshold=0.05,
        effect_direction=effect_direction,
        view=view,
        comparison=comparison or EdaComparison(group_a=["normal"], group_b=["febrile"]),
        caption="" if caption is None else caption,
    )


def test_the_viz_chunk_reports_the_measured_totals() -> None:
    chunk = _viz_chunk(
        view=_view([_point(1, retained=True)], total_points=5511),
    )
    assert chunk.type == "data-eda.viz"
    assert chunk.data["chart"] == "volcano"
    assert chunk.data["totalPoints"] == 5511
    assert chunk.data["retainedPoints"] == 1
    assert chunk.data["effectDirection"] == "upAndDown"


def test_the_viz_chunk_splits_the_retained_genes_by_the_side_they_sit_on() -> None:
    points = [_point(i, retained=True) for i in range(996)]
    points.extend(_point(2000 + i, retained=True, effect=-2.0) for i in range(1138))
    points.extend(_point(5000 + i, retained=False) for i in range(3437))
    chunk = _viz_chunk(view=_view(points))
    assert (
        chunk.data["totalPoints"],
        chunk.data["retainedPoints"],
        len(chunk.data["retainedUpIds"]),
        len(chunk.data["retainedDownIds"]),
    ) == (5571, 2134, 996, 1138)
    assert chunk.data["retainedUpIds"][0] == "PF3D7_0000000"
    assert chunk.data["retainedDownIds"][0] == "PF3D7_0002000"


def test_the_viz_chunk_carries_the_caption_the_model_wrote() -> None:
    chunk = _viz_chunk(
        view=_view([_point(1, retained=True)]),
        caption="Genes higher in febrile samples than in normal samples",
    )
    assert chunk.data["caption"] == (
        "Genes higher in febrile samples than in normal samples"
    )


def test_the_viz_chunk_leaves_the_caption_empty_when_unset() -> None:
    chunk = _viz_chunk(view=_view([]))
    assert chunk.data["caption"] == ""


def test_compact_viz_chunk_with_artifact_omits_points_and_keeps_totals() -> None:
    artifact_id = uuid4()
    points = [_point(i, retained=True) for i in range(4)]
    points.append(_point(10, retained=True, effect=-2.0))
    points.append(_point(11, retained=False))
    chunk = eda_viz_chunk(
        dataset_id="DS_e973eadd57",
        analysis_id=ANALYSIS_ID,
        effect_size_threshold=1.0,
        significance_threshold=0.05,
        effect_direction="upAndDown",
        view=_view(points),
        comparison=EdaComparison(group_a=["normal"], group_b=["febrile"]),
        artifact_id=artifact_id,
    )
    assert chunk.data["artifactId"] == str(artifact_id)
    assert chunk.data["points"] == []
    assert chunk.data["retainedUpIds"] == []
    assert chunk.data["retainedDownIds"] == []
    assert chunk.data["retainedUpCount"] == 4
    assert chunk.data["retainedDownCount"] == 1
    assert chunk.data["retainedPoints"] == 5
    parsed = EdaVizPart.model_validate(chunk.data)
    assert parsed.retained_points == 5


def test_the_viz_chunk_names_the_labels_of_both_groups() -> None:
    chunk = _viz_chunk(
        view=_view([]),
        comparison=EdaComparison(group_a=["24h pbm"], group_b=["18h pbm", "36h pbm"]),
    )
    assert chunk.data["comparison"] == {
        "groupA": ["24h pbm"],
        "groupB": ["18h pbm", "36h pbm"],
    }


def test_the_viz_chunk_refuses_a_direction_no_chart_draws() -> None:
    with pytest.raises(ValidationError):
        _viz_chunk(view=_view([]), effect_direction="sideways")


def test_the_viz_chunk_caps_the_points_and_keeps_every_retained_one() -> None:
    """The cap is below the measured 5511 rows, so the order decides who survives."""
    points = [_point(i, retained=False) for i in range(4500)]
    points.extend(_point(9000 + i, retained=True) for i in range(20))
    chunk = _viz_chunk(view=_view(points))
    sent = chunk.data["points"]
    assert len(sent) == 4000
    assert sum(1 for point in sent if point["retained"]) == 20


def test_the_viz_chunk_lists_every_retained_id_beyond_the_plot_cap() -> None:
    """A comparison that keeps 4,402 genes plots 4,000 and lists all 4,402."""
    points = [_point(i, retained=i % 3 != 0) for i in range(6603)]
    kept = [point.point_id for point in points if point.retained]
    chunk = _viz_chunk(view=_view(points))
    assert (len(chunk.data["points"]), chunk.data["retainedUpIds"]) == (
        4000,
        kept,
    )
    assert len(kept) == 4402


def test_a_plot_without_its_retained_ids_is_refused() -> None:
    chunk = _viz_chunk(view=_view([_point(1, retained=True)]))
    stale = {k: v for k, v in chunk.data.items() if k != "retainedUpIds"}
    with pytest.raises(ValidationError, match="retainedUpIds"):
        EdaVizPart.model_validate(stale)


async def test_the_analysis_state_chunk_names_the_part_kind(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(binding, "subset_entity_counts", _entity_counts)
    entry, study = await phenotype_study("plasmodb", PHENOTYPE_DATASET)
    chunk = eda_analysis_state_chunk(
        await binding.analysis_state(
            site_id="plasmodb",
            dataset_id=PHENOTYPE_DATASET,
            entry=permission_facts(entry),
            study=study,
            analysis=analysis_detail(),
            revision=3,
        )
    )
    assert chunk.type == "data-eda.analysis-state"
    assert chunk.data["analysisId"] == ANALYSIS_ID
    assert chunk.data["analysisUrl"] == (
        f"https://qa.plasmodb.org/plasmo.qa/app/workspace/analyses/"
        f"{PHENOTYPE_DATASET}/{ANALYSIS_ID}"
    )
    assert chunk.data["numFilters"] == 1
    assert chunk.data["revision"] == 3
    assert chunk.data["filterSummaries"] == ["Species is one of P. berghei"]
    assert chunk.data["entityCounts"] == [
        {
            "entityId": PHENOTYPE_ENTITY,
            "entityDisplayName": "Gene Phenotype Data",
            "count": 4011,
            "unfilteredCount": 4279,
        }
    ]
    assert chunk.data["filters"] == [
        {
            "entityId": PHENOTYPE_ENTITY,
            "variableId": SPECIES_VARIABLE,
            "type": "stringSet",
            "stringSet": ["P. berghei"],
        }
    ]
