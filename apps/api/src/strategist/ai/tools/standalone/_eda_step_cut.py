"""The cut an export of the open analysis writes, on the scale its compute
names, and the step that cut plans."""

from __future__ import annotations

from dataclasses import replace
from typing import NamedTuple

from pydantic_ai.exceptions import ModelRetry
from veupathdb.eda import EdaAnalysisDetail

from strategist.ai.graph.thread_requirements import ThreadRequirements
from strategist.ai.tools.standalone._eda_step_arguments import VolcanoCut
from strategist.ai.tools.standalone._eda_step_guard import (
    the_subset_basis,
    volcano_thresholds,
)
from strategist.domain.eda_thread import ConversationAnalysisView
from strategist.domain.log2_scale import scale_of
from strategist.domain.strategy.constraints import Constraint
from strategist.domain.strategy.fold_grounding import rescaled_cut
from strategist.services.eda.compute import NoComputationError, VolcanoThresholds
from strategist.services.eda.export import read_the_export
from strategist.services.eda.gene_subset import (
    NoGeneSubsetError,
    refuse_a_subset_that_selects_no_genes,
)
from strategist.services.eda.steps import (
    EdaStepPlan,
    eda_step_node,
    on_the_sites_own_search,
)


async def _planned_export(
    binding: ConversationAnalysisView,
    analysis: EdaAnalysisDetail,
    *,
    thresholds: VolcanoThresholds | None,
) -> EdaStepPlan:
    """The step the analysis exports, once it is known to hold genes, on the
    site's user-dataset search when the study is the researcher's upload."""
    try:
        if thresholds is None:
            await refuse_a_subset_that_selects_no_genes(
                binding.site_id, dataset_id=binding.dataset_id, analysis=analysis
            )
    except NoGeneSubsetError as exc:
        raise ModelRetry(exc.retry) from exc
    try:
        reading = await read_the_export(
            binding.site_id,
            dataset_id=binding.dataset_id,
            analysis=analysis,
            thresholds=thresholds,
        )
        plan = eda_step_node(
            analysis,
            dataset_id=binding.dataset_id,
            thresholds=thresholds,
            reading=reading,
        )
    except NoComputationError as exc:
        msg = (
            f"{exc} Call run_eda_compute to run the differential expression, "
            f"then export the genes that pass its thresholds."
        )
        raise ModelRetry(msg) from exc
    return await on_the_sites_own_search(binding.site_id, plan)


class Rescaled(NamedTuple):
    """The cut a number written on the other scale stands for, and the sentence
    that says so."""

    cut: float
    sentence: str


def _on_the_computes_scale(
    label: str, threshold: float, requirements: list[Constraint]
) -> Rescaled | None:
    """The cut a stated fold cut written on the other scale stands for on the
    scale the compute names its effect size on, or None."""
    found = rescaled_cut(threshold, scale_of(label), requirements)
    if found is None:
        return None
    words = found.requirement.quote or found.requirement.requested_value
    cut = found.cut
    return Rescaled(
        cut, f"{words!r} is {cut:g} on the {label} scale, so the cut is {cut:g}."
    )


async def the_cut(
    binding: ConversationAnalysisView,
    analysis: EdaAnalysisDetail,
    cut: VolcanoCut | None,
    thread: ThreadRequirements,
) -> tuple[VolcanoThresholds | None, EdaStepPlan, Rescaled | None]:
    """The cut the export writes, its plan with what its subset rests on, and
    the rescaling a stated fold cut written on the other scale took. A
    subset cut that no message states, no card picked and no picked tail rule
    meets is refused before the export is planned."""
    thresholds = volcano_thresholds(analysis, cut)
    bases = await the_subset_basis(
        binding.site_id, binding.dataset_id, analysis, thread=thread
    )
    plan = await _planned_export(binding, analysis, thresholds=thresholds)
    rescaled = (
        None
        if cut is None
        else _on_the_computes_scale(
            plan.binding.effect_size_label,
            cut.effect_size_threshold,
            thread.requirements,
        )
    )
    if cut is not None and rescaled is not None:
        rescaled_cut = cut.model_copy(update={"effect_size_threshold": rescaled.cut})
        thresholds = volcano_thresholds(analysis, rescaled_cut)
        plan = await _planned_export(binding, analysis, thresholds=thresholds)
    based = plan.binding.model_copy(update={"subset_basis": bases})
    return thresholds, replace(plan, binding=based), rescaled


__all__ = ["Rescaled", "the_cut"]
