"""The cut an export of the open analysis writes, on the scale its compute
names, and the step that cut plans."""

from __future__ import annotations

from dataclasses import replace

from pydantic_ai.exceptions import ModelRetry
from veupathdb.eda import EdaAnalysisDetail

from strategist.ai.graph.state import StrategyDomainState
from strategist.ai.tools.standalone._eda_step_arguments import VolcanoCut
from strategist.ai.tools.standalone._eda_step_guard import (
    the_subset_basis,
    volcano_thresholds,
)
from strategist.domain.eda_thread import ConversationAnalysisView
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


async def the_cut(
    binding: ConversationAnalysisView,
    analysis: EdaAnalysisDetail,
    cut: VolcanoCut | None,
    thread: StrategyDomainState,
) -> tuple[VolcanoThresholds | None, EdaStepPlan]:
    """The cut the export writes, and its plan with what its subset rests on. A
    subset cut that no card picked and no picked tail rule meets is refused
    before the export is planned."""
    thresholds = volcano_thresholds(analysis, cut)
    bases = await the_subset_basis(
        binding.site_id, binding.dataset_id, analysis, thread=thread
    )
    plan = await _planned_export(binding, analysis, thresholds=thresholds)
    based = plan.binding.model_copy(update={"subset_basis": bases})
    return thresholds, replace(plan, binding=based)


__all__ = ["the_cut"]
