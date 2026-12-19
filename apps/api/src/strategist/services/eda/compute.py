"""Compute orchestration: submit, poll, read, and threshold."""

from __future__ import annotations

import asyncio
import math
from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from assistant_core.platform.pydantic_base import CamelModel
from veupathdb.eda import (
    EdaAnalysisDetail,
    EdaComputeConfig,
    EdaComputeJob,
    EdaDifferentialExpressionComputation,
    EdaDifferentialExpressionConfig,
    EdaError,
    EdaFilter,
    EdaJobStatus,
    EdaVolcanoDescriptor,
    VolcanoStatsResponse,
    VolcanoStatsRow,
    differential_expression_computations,
    get_eda_client,
)

from strategist.domain.eda_parts import EdaComparison, EdaEffectDirection
from strategist.domain.strategy.analysis_binding import CutTallies
from strategist.platform.errors import AppError, ErrorCode
from strategist.services.eda.catalog import resolve_dataset

_CONFLICT = 409

RUNNING_STATUSES: frozenset[EdaJobStatus] = frozenset({"queued", "in-progress"})


class NoComputationError(AppError):
    """The analysis carries no compute, so it has no volcano.

    The status is a conflict: the request is well formed and the analysis is
    not in a state that can answer it.
    """

    def __init__(self, detail: str) -> None:
        super().__init__(
            code=ErrorCode.EDA_COMPUTE_NOT_RUN,
            title="No comparison has run",
            status=_CONFLICT,
            detail=detail,
        )


class VolcanoThresholds(CamelModel):
    """The volcano cut both surfaces and the export share."""

    effect_size_threshold: float
    significance_threshold: float
    effect_direction: EdaEffectDirection = "upAndDown"
    use_adjusted_p_value: bool = False


DEFAULT_VOLCANO_CUT = VolcanoThresholds(
    effect_size_threshold=1.0, significance_threshold=0.05
)


@dataclass(frozen=True, slots=True)
class RetainedSummary:
    """How many points pass the thresholds, and how many could not be read."""

    total_rows: int
    unparseable_rows: int
    retained: int
    retained_up: int
    retained_down: int


def _as_float(value: str | None) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except ValueError:
        return None


def _numbers(
    row: VolcanoStatsRow, *, use_adjusted_p_value: bool = False
) -> tuple[float, float] | None:
    """The row's effect size and thresholded p-value, or None when unreadable.

    Matches web-monorepo's getThresholdedPValue: missing or NaN adjusted
    p-values never pass when thresholding on adjusted p-value.
    """
    effect = _as_float(row.effect_size)
    raw_p = row.adjusted_p_value if use_adjusted_p_value else row.p_value
    p_value = _as_float(raw_p)
    if effect is None or p_value is None or math.isnan(effect) or math.isnan(p_value):
        return None
    return effect, p_value


def _retained(
    stats: VolcanoStatsResponse,
    *,
    effect_size_threshold: float,
    significance_threshold: float,
    effect_direction: str,
    use_adjusted_p_value: bool = False,
) -> Iterator[tuple[VolcanoStatsRow, float]]:
    for row in stats.statistics:
        numbers = _numbers(row, use_adjusted_p_value=use_adjusted_p_value)
        if numbers is None:
            continue
        effect, p_value = numbers
        if abs(effect) < effect_size_threshold:
            continue
        if p_value > significance_threshold:
            continue
        if effect_direction == "upOnly" and effect < 0:
            continue
        if effect_direction == "downOnly" and effect > 0:
            continue
        yield row, effect


@dataclass(frozen=True, slots=True)
class RetainedSides:
    up: list[str]
    down: list[str]

    @property
    def kept(self) -> list[str]:
        return [*self.up, *self.down]


def retained_sides(
    stats: VolcanoStatsResponse,
    *,
    effect_size_threshold: float,
    significance_threshold: float,
    effect_direction: str = "upAndDown",
    use_adjusted_p_value: bool = False,
) -> RetainedSides:
    up: list[str] = []
    down: list[str] = []
    for row, effect in _retained(
        stats,
        effect_size_threshold=effect_size_threshold,
        significance_threshold=significance_threshold,
        effect_direction=effect_direction,
        use_adjusted_p_value=use_adjusted_p_value,
    ):
        (up if effect >= 0 else down).append(row.point_id)
    return RetainedSides(up=up, down=down)


def retained_summary(
    stats: VolcanoStatsResponse,
    *,
    effect_size_threshold: float,
    significance_threshold: float,
    effect_direction: str = "upAndDown",
    use_adjusted_p_value: bool = False,
) -> RetainedSummary:
    """Count the points the WDK step would deliver for these thresholds."""
    sides = retained_sides(
        stats,
        effect_size_threshold=effect_size_threshold,
        significance_threshold=significance_threshold,
        effect_direction=effect_direction,
        use_adjusted_p_value=use_adjusted_p_value,
    )
    return RetainedSummary(
        total_rows=len(stats.statistics),
        unparseable_rows=sum(
            1
            for row in stats.statistics
            if _numbers(row, use_adjusted_p_value=use_adjusted_p_value) is None
        ),
        retained=len(sides.kept),
        retained_up=len(sides.up),
        retained_down=len(sides.down),
    )


def cut_tallies(stats: VolcanoStatsResponse, cut: VolcanoThresholds) -> CutTallies:
    """The genes the compute tested, and how many each reading of the cut keeps."""

    def kept(effect: float, significance: float, direction: str) -> RetainedSummary:
        return retained_summary(
            stats,
            effect_size_threshold=effect,
            significance_threshold=significance,
            effect_direction=direction,
            use_adjusted_p_value=cut.use_adjusted_p_value,
        )

    effect, significance = cut.effect_size_threshold, cut.significance_threshold
    both = kept(effect, significance, "upAndDown")
    return CutTallies(
        tested=both.total_rows - both.unparseable_rows,
        retained=kept(effect, significance, cut.effect_direction).retained,
        retained_up=both.retained_up,
        retained_down=both.retained_down,
    )


@dataclass(frozen=True, slots=True)
class VolcanoPoint:
    """One gene on the volcano, and whether this cut keeps it."""

    point_id: str
    effect_size: float
    p_value: float | None
    adjusted_p_value: float | None
    retained: bool


@dataclass(frozen=True, slots=True)
class VolcanoView:
    """Every readable point of one compute, marked against one cut."""

    effect_size_label: str
    total_points: int
    retained_up_ids: list[str]
    retained_down_ids: list[str]
    points: list[VolcanoPoint]


def volcano_view(
    stats: VolcanoStatsResponse,
    *,
    thresholds: VolcanoThresholds,
) -> VolcanoView:
    """The plot both surfaces draw.

    A row with no readable effect size has no x coordinate and is dropped. A
    row with no readable p-value keeps its place and never passes the cut.
    """
    sides = retained_sides(
        stats,
        effect_size_threshold=thresholds.effect_size_threshold,
        significance_threshold=thresholds.significance_threshold,
        effect_direction=thresholds.effect_direction,
        use_adjusted_p_value=thresholds.use_adjusted_p_value,
    )
    kept = set(sides.kept)
    points = [
        VolcanoPoint(
            point_id=row.point_id,
            effect_size=effect,
            p_value=_as_float(row.p_value),
            adjusted_p_value=_as_float(row.adjusted_p_value),
            retained=row.point_id in kept,
        )
        for row in stats.statistics
        if (effect := _as_float(row.effect_size)) is not None
    ]
    return VolcanoView(
        effect_size_label=stats.effect_size_label,
        total_points=len(stats.statistics),
        retained_up_ids=sides.up,
        retained_down_ids=sides.down,
        points=points,
    )


_READ_ATTEMPTS = 3
_READ_BACKOFF_SECONDS = 2.0
_RETRYABLE_STATUS = 500


async def lookup_job(
    site_id: str,
    *,
    compute_name: str,
    study_id: str,
    config: EdaComputeConfig,
    filters: Sequence[EdaFilter],
) -> EdaComputeJob:
    """Ask whether this configuration has been computed, without starting it."""
    return await get_eda_client(site_id).submit_compute(
        compute_name=compute_name,
        study_id=study_id,
        config=config,
        filters=filters,
        autostart=False,
    )


async def submit_compute(
    site_id: str,
    *,
    compute_name: str,
    study_id: str,
    config: EdaComputeConfig,
    filters: Sequence[EdaFilter],
) -> EdaComputeJob:
    """Start the job, or adopt the one this configuration already addresses."""
    return await get_eda_client(site_id).submit_compute(
        compute_name=compute_name,
        study_id=study_id,
        config=config,
        filters=filters,
        autostart=True,
    )


async def poll_job(site_id: str, *, job_id: str) -> EdaComputeJob:
    """One status read. There is no push channel and no ETag."""
    return await get_eda_client(site_id).get_job(job_id)


async def read_statistics(
    site_id: str,
    *,
    compute_name: str,
    study_id: str,
    config: EdaDifferentialExpressionConfig,
    filters: Sequence[EdaFilter],
) -> VolcanoStatsResponse:
    """The completed job's statistics.

    A read right after completion can fail at the proxy, so a 5xx is retried
    and the last attempt raises whatever it raises.
    """
    client = get_eda_client(site_id)
    for attempt in range(_READ_ATTEMPTS - 1):
        try:
            return await client.compute_statistics(
                compute_name=compute_name,
                study_id=study_id,
                config=config,
                filters=filters,
            )
        except EdaError as exc:
            if exc.status < _RETRYABLE_STATUS:
                raise
            await asyncio.sleep(_READ_BACKOFF_SECONDS * (attempt + 1))
    return await client.compute_statistics(
        compute_name=compute_name,
        study_id=study_id,
        config=config,
        filters=filters,
    )


def comparison_of(config: EdaDifferentialExpressionConfig) -> EdaComparison:
    """The labels of both groups, in the order the configuration holds them."""
    return EdaComparison(
        group_a=[group.label for group in config.comparator.group_a],
        group_b=[group.label for group in config.comparator.group_b],
    )


def analysis_computation(
    analysis: EdaAnalysisDetail,
) -> EdaDifferentialExpressionComputation:
    """The analysis's first complete differential expression. None is a conflict."""
    computations = differential_expression_computations(analysis.descriptor)
    if not computations:
        msg = (
            f"Analysis {analysis.analysis_id} has no comparison yet; run the "
            f"differential expression first."
        )
        raise NoComputationError(msg)
    return computations[0]


def analysis_comparison(analysis: EdaAnalysisDetail) -> EdaComparison:
    """The groups the analysis's compute compares."""
    return comparison_of(analysis_computation(analysis).descriptor.configuration)


def stored_volcano_cut(analysis: EdaAnalysisDetail) -> VolcanoThresholds:
    """The cut the comparison's volcano stores, or the default cut when it has none."""
    for visualization in analysis_computation(analysis).computation.visualizations:
        match visualization.descriptor:
            case EdaVolcanoDescriptor(configuration=configuration):
                return VolcanoThresholds.model_validate(
                    configuration, from_attributes=True
                )
            case _:
                continue
    return DEFAULT_VOLCANO_CUT


async def read_cut_tallies(
    site_id: str,
    *,
    study_id: str,
    computation: EdaDifferentialExpressionComputation,
    filters: Sequence[EdaFilter],
    cut: VolcanoThresholds,
) -> CutTallies:
    """The counts of this cut, from the statistics this compute holds over these filters."""
    statistics = await read_statistics(
        site_id,
        compute_name=computation.descriptor.type,
        study_id=study_id,
        config=computation.descriptor.configuration,
        filters=filters,
    )
    return cut_tallies(statistics, cut)


async def bound_volcano(
    site_id: str,
    *,
    dataset_id: str,
    analysis: EdaAnalysisDetail,
    thresholds: VolcanoThresholds,
) -> VolcanoView:
    """The volcano of this analysis's compute, marked against one cut.

    It never starts a job: a compute that has not run is a conflict.
    """
    computation = analysis_computation(analysis)
    entry = await resolve_dataset(site_id, dataset_id)
    statistics = await read_statistics(
        site_id,
        compute_name=computation.descriptor.type,
        study_id=entry.study_id,
        config=computation.descriptor.configuration,
        filters=analysis.descriptor.subset.descriptor,
    )
    return volcano_view(statistics, thresholds=thresholds)
