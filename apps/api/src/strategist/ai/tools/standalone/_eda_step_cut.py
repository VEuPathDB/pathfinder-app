from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from uuid import UUID

from pydantic_ai import RunContext
from pydantic_ai.exceptions import ModelRetry
from veupathdb.eda import EdaAnalysisDetail

from strategist.ai.graph.state import StrategyDomainState
from strategist.ai.lead.deps import LeadDeps
from strategist.ai.tools.standalone._eda_open import open_analysis_of
from strategist.ai.tools.standalone._eda_step_export import ExportCut
from strategist.ai.tools.standalone._eda_step_guard import (
    compared_groups,
    the_subset_basis,
    volcano_thresholds,
)
from strategist.domain.eda_parts import VolcanoCut
from strategist.domain.eda_thread import ConversationAnalysisView
from strategist.domain.strategy.analysis_binding import CutTallies
from strategist.services.eda.binding import read_analysis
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


async def planned_export(
    binding: ConversationAnalysisView,
    analysis: EdaAnalysisDetail,
    *,
    thresholds: VolcanoThresholds | None,
) -> EdaStepPlan:
    """The step the analysis exports, once it is known to hold genes, on the
    site's user-dataset search when the study is the researcher's upload."""
    if thresholds is None:
        await refuse_a_subset_that_selects_no_genes(
            binding.site_id, dataset_id=binding.dataset_id, analysis=analysis
        )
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
            f"{exc} Call run_study_comparison to run the differential expression, "
            f"then export the genes that pass its thresholds."
        )
        raise ModelRetry(msg) from exc
    _refuse_a_cut_that_keeps_no_gene(reading.tallies)
    return await on_the_sites_own_search(binding.site_id, plan)


def _refuse_a_cut_that_keeps_no_gene(tallies: CutTallies | None) -> None:
    if tallies is None or tallies.retained:
        return
    msg = (
        f"At this cut the comparison keeps 0 of the {tallies.tested:,} genes it "
        f"tested; at the same thresholds {tallies.retained_up:,} are higher in "
        f"group B and {tallies.retained_down:,} in group A. Loosen "
        "effect_size_threshold or significance_threshold, or change "
        "effect_direction."
    )
    raise ModelRetry(msg)


def _build_retry(refused: NoGeneSubsetError) -> ModelRetry:
    if not refused.cut_unstated:
        return ModelRetry(refused.retry)
    return ModelRetry(
        f"{refused.retry} When no message states where to cut it, call "
        "ask_study_cut first."
    )


async def the_cut(
    binding: ConversationAnalysisView,
    analysis: EdaAnalysisDetail,
    cut: VolcanoCut | None,
    thread: StrategyDomainState,
    *,
    messages: Sequence[str] = (),
) -> tuple[VolcanoThresholds | None, EdaStepPlan]:
    """The cut the export writes, and its plan with what its subset rests on. A
    subset cut that no card picked and no picked tail rule meets is refused
    before the export is planned."""
    thresholds = volcano_thresholds(analysis, cut)
    bases = await the_subset_basis(
        binding.site_id,
        binding.dataset_id,
        analysis,
        thread=thread,
        messages=messages,
    )
    try:
        plan = await planned_export(binding, analysis, thresholds=thresholds)
    except NoGeneSubsetError as exc:
        raise _build_retry(exc) from exc
    based = plan.binding.model_copy(update={"subset_basis": bases})
    return thresholds, replace(plan, binding=based)


async def opened_analysis(
    conversation_id: UUID,
) -> tuple[ConversationAnalysisView, EdaAnalysisDetail]:
    binding = await open_analysis_of(conversation_id)
    analysis = await read_analysis(binding.site_id, analysis_id=binding.analysis_id)
    return binding, analysis


async def export_cut(
    ctx: RunContext[LeadDeps], volcano: VolcanoCut | None
) -> ExportCut:
    binding, analysis = await opened_analysis(ctx.deps.state.conversation_id)
    thresholds, plan = await the_cut(
        binding,
        analysis,
        volcano,
        ctx.deps.state.domain,
        messages=ctx.deps.state.researcher_messages(),
    )
    return ExportCut(
        binding=binding,
        plan=plan,
        thresholds=thresholds,
        comparison=compared_groups(analysis, thresholds),
    )


__all__ = ["export_cut", "opened_analysis", "planned_export"]
