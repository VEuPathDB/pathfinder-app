"""The chunks the EDA tools attach to their return metadata."""

from __future__ import annotations

from uuid import UUID

from pydantic import TypeAdapter
from pydantic_ai.ui.vercel_ai.response_types import DataChunk

from strategist.ai.graph.state import StrategyDomainState
from strategist.domain.eda_parts import (
    EdaAnalysisState,
    EdaComparison,
    EdaEffectDirection,
    EdaEntityCount,
    EdaPcaPart,
    EdaStatisticsPart,
    EdaSubsetPreviewPart,
    EdaVizPart,
)
from strategist.domain.eda_thread import EdaAnalysisFacts
from strategist.services.eda.authoring import SubsetPreview, distribution_series
from strategist.services.eda.compute import VolcanoView
from strategist.services.eda.viz_artifacts import volcano_points_for_plot

# A direction the chart cannot draw is refused here, not rendered wrong.
_EFFECT_DIRECTION: TypeAdapter[EdaEffectDirection] = TypeAdapter(EdaEffectDirection)


def eda_analysis_state_chunk(state: EdaAnalysisState) -> DataChunk:
    """Put the analysis state the tab also reads onto the thread.

    The id is the analysis id, so repeats inside one message reconcile to
    one part.
    """
    return DataChunk(
        type="data-eda.analysis-state",
        id=state.analysis_id,
        data=state.model_dump(by_alias=True, mode="json"),
    )


def analysis_state_chunks_if_changed(
    state: EdaAnalysisState,
    *,
    domain: StrategyDomainState,
) -> list[DataChunk]:
    """The state card, or nothing when the thread already shows this state.

    The card restates the whole analysis, so a state that reads the same adds
    no information.
    """
    facts = EdaAnalysisFacts.model_validate(state, from_attributes=True)
    if domain.eda_analysis == facts:
        return []
    domain.eda_analysis = facts
    return [eda_analysis_state_chunk(state)]


def eda_subset_preview_chunk(
    *,
    dataset_id: str,
    analysis_id: str,
    preview: SubsetPreview,
    variable_id: str | None,
    variable_display_name: str,
    is_multi_valued: bool,
    caption: str = "",
) -> DataChunk:
    """The subset's size and one variable's shape under it."""
    payload = EdaSubsetPreviewPart(
        dataset_id=dataset_id,
        analysis_id=analysis_id,
        entity_counts=[
            EdaEntityCount(
                entity_id=preview.entity_id,
                entity_display_name=preview.entity_display_name,
                count=preview.count,
                unfiltered_count=preview.unfiltered_count,
            )
        ],
        distribution=distribution_series(
            preview.distribution,
            variable_id=variable_id,
            variable_display_name=variable_display_name,
            is_multi_valued=is_multi_valued,
        ),
        distribution_note=preview.distribution_note,
        caption=caption,
    )
    return DataChunk(
        type="data-eda.subset-preview",
        data=payload.model_dump(by_alias=True, mode="json"),
    )


def eda_viz_chunk(
    *,
    dataset_id: str,
    analysis_id: str,
    effect_size_threshold: float,
    significance_threshold: float,
    effect_direction: str,
    view: VolcanoView,
    comparison: EdaComparison,
    caption: str = "",
    artifact_id: UUID | None = None,
    task_id: str | None = None,
) -> DataChunk:
    """The volcano chunk: compact with an artifact reference, or inline points.

    When ``artifact_id`` is present, the full point cloud and retained id lists
    live in ``eda_viz_artifacts`` and load on demand instead of bloating the
    conversation event log.
    """
    direction = _EFFECT_DIRECTION.validate_python(effect_direction)
    if artifact_id is not None:
        payload = EdaVizPart(
            dataset_id=dataset_id,
            analysis_id=analysis_id,
            chart="volcano",
            effect_size_label=view.effect_size_label,
            effect_size_threshold=effect_size_threshold,
            significance_threshold=significance_threshold,
            effect_direction=direction,
            total_points=view.total_points,
            points=[],
            retained_up_ids=[],
            retained_down_ids=[],
            artifact_id=str(artifact_id),
            retained_up_count=len(view.retained_up_ids),
            retained_down_count=len(view.retained_down_ids),
            caption=caption,
            comparison=comparison,
            task_id=task_id,
        )
    else:
        payload = EdaVizPart(
            dataset_id=dataset_id,
            analysis_id=analysis_id,
            chart="volcano",
            effect_size_label=view.effect_size_label,
            effect_size_threshold=effect_size_threshold,
            significance_threshold=significance_threshold,
            effect_direction=direction,
            total_points=view.total_points,
            points=volcano_points_for_plot(view),
            retained_up_ids=view.retained_up_ids,
            retained_down_ids=view.retained_down_ids,
            caption=caption,
            comparison=comparison,
            task_id=task_id,
        )
    dumped = payload.model_dump(by_alias=True, mode="json")
    if task_id is None:
        dumped.pop("taskId", None)
    if artifact_id is None:
        dumped.pop("artifactId", None)
        dumped.pop("retainedUpCount", None)
        dumped.pop("retainedDownCount", None)
    return DataChunk(
        type="data-eda.viz",
        data=dumped,
    )


def eda_pca_chunk(part: EdaPcaPart) -> DataChunk:
    """The samples on the first two components. The id is the statistic's, so a
    second read of the same reduction in one message replaces the first."""
    dumped = part.model_dump(by_alias=True, mode="json")
    if part.task_id is None:
        dumped.pop("taskId", None)
    return DataChunk(
        type="data-eda.pca",
        id=part.statistic_id,
        data=dumped,
    )


def eda_statistics_chunk(part: EdaStatisticsPart) -> DataChunk:
    """One statistic the service computed, keyed by its id like the reduction."""
    return DataChunk(
        type="data-eda.statistics",
        id=part.statistic_id,
        data=part.model_dump(by_alias=True, mode="json"),
    )
