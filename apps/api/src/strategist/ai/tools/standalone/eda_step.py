"""Export the open EDA analysis into the researcher's strategy as a WDK step."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from pydantic_ai import RunContext
from pydantic_ai.exceptions import ModelRetry
from pydantic_ai.messages import ToolReturn
from veupathdb.errors import ValidationError
from veupathdb_mcp import ToolErrorPayload

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.tools.standalone._eda_open import open_analysis
from strategist.ai.tools.standalone._eda_step_arguments import (
    StrategyPlacement,
    VolcanoCut,
    replaced_step,
)
from strategist.ai.tools.standalone._eda_step_cut import the_cut
from strategist.ai.tools.standalone._eda_step_export import (
    EdaStepCreated,
    ExportCut,
    export_context,
    export_landed,
    the_graph,
)
from strategist.ai.tools.standalone._eda_step_guard import (
    compared_groups,
    refuse_a_recut_of_another_dataset,
)
from strategist.ai.tools.standalone._eda_step_write import ExportJoin, export_write
from strategist.ai.tools.standalone._validation_helpers import validation_model_retry
from strategist.ai.tools.standalone.strategy_refusals import (
    departures_refused,
    operation_refused_message,
)
from strategist.domain.strategy.operations import GraphOperation
from strategist.domain.strategy.operations.apply import ApplyError
from strategist.domain.strategy.session import StrategyGraph
from strategist.services.eda.binding import read_analysis
from strategist.services.eda.steps import EdaStepPlan
from strategist.services.strategies.commit import (
    CommitResult,
    apply_operations_and_commit,
)

EXPORT_DESCRIPTION: Final = """\
Export the open EDA analysis into the strategy as a step, an ordinary WDK step from \
then on.

Leave volcano unset to export the subset's genes; the subset needs a filter on the \
gene entity. Pass volcano with effect_size_threshold and significance_threshold to \
export the genes a completed run_eda_compute keeps: a gene passes when the absolute \
effect size is at or above the first and the p-value at or below the second. \
effect_direction keeps upOnly the genes higher in group B, downOnly those higher in \
group A, upAndDown both. effect_size_threshold is on the scale the compute's \
effectSizeLabel names: state the researcher's cut on that scale before you pass it, so \
a 2-fold cut on a log2 scale is 1. The result's selection and guidance say what was \
kept, so repeat them.

placement names where the step goes; unset adds it as a new root. into_slot fills a \
free input of a combine. replace puts the export in the place of a step, and the \
replaced branch leaves; use it to recut an export of the open analysis. beside_root \
joins the export to the strategy under a new combine: INTERSECT keeps the genes both \
hold, UNION either, MINUS drops the export's genes.

Available once preview_eda_subset has counted the open analysis."""


async def export_the_analysis(
    ctx: RunContext[LeadDeps],
    *,
    placement: StrategyPlacement | None = None,
    volcano: VolcanoCut | None = None,
) -> ToolReturn[EdaStepCreated | ToolErrorPayload]:
    opened = await _open_the_export(ctx, volcano, placement)
    plan = opened.cut.plan
    write = export_write(ctx, opened.graph, plan.node, placement=placement)
    result = await _commit_the_export(ctx, plan, write.ops)
    return opened.landed(ctx, opened.cut, result, write.join)


@dataclass(frozen=True)
class _OpenedExport:
    cut: ExportCut
    graph: StrategyGraph
    replace_step_id: str | None

    def landed(
        self,
        ctx: RunContext[LeadDeps],
        cut: ExportCut,
        result: CommitResult,
        join: ExportJoin | None,
    ) -> ToolReturn[EdaStepCreated | ToolErrorPayload]:
        return export_landed(
            ctx,
            cut,
            node=cut.plan.node,
            graph=self.graph,
            result=result,
            replace_step_id=self.replace_step_id,
            join=join,
        )


async def _open_the_export(
    ctx: RunContext[LeadDeps],
    volcano: VolcanoCut | None,
    placement: StrategyPlacement | None,
) -> _OpenedExport:
    cut = await _cut(ctx, volcano)
    graph = the_graph(ctx.deps.runtime.strategy_session)
    replace_step_id = replaced_step(placement)
    if replace_step_id is not None:
        refuse_a_recut_of_another_dataset(
            graph, replace_step_id, cut.binding.dataset_id
        )
    return _OpenedExport(cut=cut, graph=graph, replace_step_id=replace_step_id)


async def _cut(ctx: RunContext[LeadDeps], volcano: VolcanoCut | None) -> ExportCut:
    binding = await open_analysis(ctx)
    analysis = await read_analysis(binding.site_id, analysis_id=binding.analysis_id)
    thresholds, plan = await the_cut(binding, analysis, volcano, ctx.deps.state.domain)
    return ExportCut(
        binding=binding,
        plan=plan,
        thresholds=thresholds,
        comparison=compared_groups(analysis, thresholds),
    )


async def _commit_the_export(
    ctx: RunContext[LeadDeps],
    plan: EdaStepPlan,
    ops: Sequence[GraphOperation],
) -> CommitResult:
    deps = export_context(ctx, {plan.node.id: plan.stamped})
    try:
        with departures_refused():
            return await apply_operations_and_commit(deps=deps, ops=ops)
    except ValidationError as exc:
        raise validation_model_retry(exc, searchName=plan.node.search_name) from exc
    except ApplyError as exc:
        msg = operation_refused_message(str(exc), wrote="export")
        raise ModelRetry(msg) from exc
