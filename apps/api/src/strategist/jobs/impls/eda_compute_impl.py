"""Worker-side impl for ``run_study_comparison``.

The impl drives the compute to a terminal state and returns its statistics
summary. It creates no step: a worker context has no strategy session, and the
agent creates the step after the resume, when the job's cache is warm.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from assistant_core.memory.store import MemoryStore
from assistant_core.platform.pydantic_base import CamelModel
from assistant_core.tasks.progress import TaskProgressEmitter
from veupathdb.domain import validate_compute_config
from veupathdb.eda import (
    EdaComputation,
    EdaDifferentialExpressionComputation,
    EdaDifferentialExpressionConfig,
    EdaDifferentialExpressionDescriptor,
    EdaVisualization,
    EdaVolcanoConfiguration,
    EdaVolcanoDescriptor,
    VolcanoStatsResponse,
)

from strategist.ai.graph.runtime import Context
from strategist.ai.tools.standalone.eda_stream_parts import eda_viz_chunk
from strategist.domain.eda_parts import EdaComparison, EdaComputeSummary
from strategist.domain.eda_thread import ConversationAnalysisView
from strategist.jobs.impls.eda_thread_io import (
    announce_analysis,
    append_part,
    bound_study,
)
from strategist.services.eda.comparison import (
    analysis_patch_lock,
    apply_computation,
)
from strategist.services.eda.compute import (
    DEFAULT_VOLCANO_CUT,
    RetainedSummary,
    VolcanoView,
    comparison_of,
    lookup_job,
    read_statistics,
    retained_summary,
    volcano_view,
)
from strategist.services.eda.compute_jobs import refusal_of, settled_job
from strategist.services.eda.direction import sign_sentence
from strategist.services.eda.expression_vars import resolve_expression_inputs
from strategist.services.eda.group_samples import group_samples, too_few_samples
from strategist.services.eda.viz_artifacts import store_viz_artifact

_COMPUTE_NAME = "differentialexpression"


def _config(
    *,
    identifier_variable: dict[str, str],
    value_variable: dict[str, str],
    comparator_variable: dict[str, str],
    group_a_labels: list[str],
    group_b_labels: list[str],
    method: str,
) -> EdaDifferentialExpressionConfig:
    """The compute's configuration, through the model that refuses a bad one."""
    return EdaDifferentialExpressionConfig.model_validate(
        {
            "identifier_variable": identifier_variable,
            "value_variable": value_variable,
            "comparator": {
                "variable": comparator_variable,
                "group_a": [{"label": label} for label in group_a_labels],
                "group_b": [{"label": label} for label in group_b_labels],
            },
            "differential_expression_method": method,
        },
    )


def compared_computation(
    job_id: str,
    config: EdaDifferentialExpressionConfig,
    *,
    effect_size_label: str,
) -> EdaDifferentialExpressionComputation:
    """The comparison the analysis carries, with the volcano the step reads.

    The volcano stores the label of the compute's effect size, so a step keeps its unit.
    """
    descriptor = EdaDifferentialExpressionDescriptor(configuration=config)
    computation = EdaComputation(
        computation_id=job_id,
        descriptor=descriptor,
        visualizations=[
            EdaVisualization(
                visualization_id=job_id,
                descriptor=EdaVolcanoDescriptor(
                    configuration=EdaVolcanoConfiguration(
                        effect_size_threshold=DEFAULT_VOLCANO_CUT.effect_size_threshold,
                        significance_threshold=DEFAULT_VOLCANO_CUT.significance_threshold,
                        effect_size_label=effect_size_label,
                    ),
                ),
            ),
        ],
    )
    return EdaDifferentialExpressionComputation(
        computation=computation, descriptor=descriptor
    )


async def _persist_volcano_artifact(
    *,
    conversation_id: UUID,
    view: VolcanoView,
) -> UUID | None:
    return await store_viz_artifact(conversation_id=conversation_id, view=view)


async def _announce_volcano(
    *,
    conversation_id: UUID,
    binding: ConversationAnalysisView,
    statistics: VolcanoStatsResponse,
    config: EdaDifferentialExpressionConfig,
    caption: str,
    task_id: str,
) -> None:
    """Put the plot of the default cut on the thread, beside the state."""
    view = volcano_view(statistics, thresholds=DEFAULT_VOLCANO_CUT)
    artifact_id = await _persist_volcano_artifact(
        conversation_id=conversation_id,
        view=view,
    )
    chunk = eda_viz_chunk(
        dataset_id=binding.dataset_id,
        analysis_id=binding.analysis_id,
        effect_size_threshold=DEFAULT_VOLCANO_CUT.effect_size_threshold,
        significance_threshold=DEFAULT_VOLCANO_CUT.significance_threshold,
        effect_direction=DEFAULT_VOLCANO_CUT.effect_direction,
        view=view,
        comparison=comparison_of(config),
        caption=caption,
        artifact_id=artifact_id,
        task_id=task_id,
    )
    await append_part(conversation_id=conversation_id, chunk=chunk)


class EdaComputeResult(CamelModel):
    """The summary the agent resumes with, counted at the default cut."""

    job_id: str
    status: str
    compute_name: str
    method: str
    effect_size_label: str
    genes_tested: int
    genes_unreadable: int
    effect_size_threshold: float
    significance_threshold: float
    retained: int
    retained_up: int
    retained_down: int
    comparison: EdaComparison
    sign_rule: str
    guidance: str
    compute: EdaComputeSummary | None = None


def compute_result(
    *,
    job_id: str,
    status: str,
    method: str,
    effect_size_label: str,
    summary: RetainedSummary,
    comparison: EdaComparison,
    compute: EdaComputeSummary | None = None,
) -> EdaComputeResult:
    """The summary the agent resumes with, each side named by its group."""
    cut = DEFAULT_VOLCANO_CUT
    higher_in_b = ", ".join(comparison.group_b)
    higher_in_a = ", ".join(comparison.group_a)
    return EdaComputeResult(
        job_id=job_id,
        status=status,
        compute_name=_COMPUTE_NAME,
        method=method,
        effect_size_label=effect_size_label,
        genes_tested=summary.total_rows,
        genes_unreadable=summary.unparseable_rows,
        effect_size_threshold=cut.effect_size_threshold,
        significance_threshold=cut.significance_threshold,
        retained=summary.retained,
        retained_up=summary.retained_up,
        retained_down=summary.retained_down,
        comparison=comparison,
        compute=compute,
        sign_rule=sign_sentence(comparison),
        guidance=(
            f"{summary.retained} of {summary.total_rows} genes pass an effect "
            f"size of {cut.effect_size_threshold} and a p-value of "
            f"{cut.significance_threshold}: {summary.retained_up} higher in "
            f"{higher_in_b} and {summary.retained_down} higher in {higher_in_a}. "
            f"upOnly keeps the {summary.retained_up}, downOnly the "
            f"{summary.retained_down}. The figure lists the gene ids of each side "
            f"for the researcher to copy. A strategy step exports them under those "
            f"thresholds, or under different ones to change the cut; only Build "
            f"writes that step. Effect sizes are on the {effect_size_label} scale, "
            f"and a cut is written on that scale."
        ),
    )


async def run_eda_compute_impl(
    *,
    context: Context,
    task_id: UUID,
    conversation_id: UUID,
    progress: TaskProgressEmitter,
    memory_store: MemoryStore | None,
    comparator_variable: dict[str, str],
    group_a_labels: list[str],
    group_b_labels: list[str],
    value_variable_id: str | None = None,
    identifier_variable: dict[str, str] | None = None,
    value_variable: dict[str, str] | None = None,
    method: str | None = None,
    caption: str = "",
    **_extra: Any,
) -> dict[str, Any]:
    """Drive one differential-expression job and summarise its statistics."""
    del context, memory_store
    bound = await bound_study(conversation_id=conversation_id)
    binding = bound.binding
    if identifier_variable is None or value_variable is None or method is None:
        inferred = resolve_expression_inputs(
            bound.study, value_variable_id=value_variable_id
        )
        identifier_variable = (
            identifier_variable
            or inferred.identifier_variable.model_dump(by_alias=True, mode="json")
        )
        value_variable = value_variable or inferred.value_variable.model_dump(
            by_alias=True, mode="json"
        )
        method = method or inferred.method
    config = _config(
        identifier_variable=identifier_variable,
        value_variable=value_variable,
        comparator_variable=comparator_variable,
        group_a_labels=group_a_labels,
        group_b_labels=group_b_labels,
        method=method,
    )
    errors = validate_compute_config(bound.study, config)
    if errors:
        raise ValueError(" ".join(errors))

    samples = await group_samples(
        binding.site_id, study=bound.study, config=config, filters=bound.filters
    )
    refusal = too_few_samples(samples, method=method)
    if refusal is not None:
        held = await lookup_job(
            binding.site_id,
            compute_name=_COMPUTE_NAME,
            study_id=bound.entry.study_id,
            config=config,
            filters=bound.filters,
        )
        if held.status != "complete":
            raise refusal

    job = await settled_job(
        binding.site_id,
        compute_name=_COMPUTE_NAME,
        study_id=bound.entry.study_id,
        config=config,
        filters=bound.filters,
        progress=progress,
    )
    if job.status != "complete":
        raise refusal_of(
            job,
            job_name="differential-expression",
            stated=None if samples is None else samples.stated,
        )

    await progress.update(percent=0.9, message="Reading the statistics")
    statistics = await read_statistics(
        binding.site_id,
        compute_name=_COMPUTE_NAME,
        study_id=bound.entry.study_id,
        config=config,
        filters=bound.filters,
    )
    summary = retained_summary(
        statistics,
        effect_size_threshold=DEFAULT_VOLCANO_CUT.effect_size_threshold,
        significance_threshold=DEFAULT_VOLCANO_CUT.significance_threshold,
    )
    async with analysis_patch_lock(binding.analysis_id):
        updated = await apply_computation(
            binding.site_id,
            analysis_id=binding.analysis_id,
            dataset_id=binding.dataset_id,
            computation=compared_computation(
                job.job_id, config, effect_size_label=statistics.effect_size_label
            ),
        )
        announced = await announce_analysis(
            conversation_id=conversation_id, bound=bound, analysis=updated
        )
    await _announce_volcano(
        conversation_id=conversation_id,
        binding=binding,
        statistics=statistics,
        config=config,
        caption=caption,
        task_id=str(task_id),
    )
    await progress.update(percent=1.0, message="Compute complete")
    return compute_result(
        job_id=job.job_id,
        status=job.status,
        method=method,
        effect_size_label=statistics.effect_size_label,
        summary=summary,
        comparison=comparison_of(config),
        compute=announced.compute,
    ).model_dump(by_alias=True, mode="json")
