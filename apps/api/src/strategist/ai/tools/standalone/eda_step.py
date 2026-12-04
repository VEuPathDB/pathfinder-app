"""Export the open EDA analysis into the researcher's strategy as a WDK step."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace

from pydantic_ai import RunContext
from pydantic_ai.exceptions import ModelRetry
from pydantic_ai.messages import ToolReturn
from veupathdb.errors import ValidationError
from veupathdb_mcp import ToolErrorPayload

from strategist.ai.lead.answered_strategy import the_strategy_now_answers_to
from strategist.ai.lead.sub_agent_tools import LeadDeps
from strategist.ai.tools.standalone._eda_open import open_analysis
from strategist.ai.tools.standalone._eda_step_arguments import (
    ExportPlacement,
    StrategyPlacement,
    VolcanoCut,
    replaced_step,
)
from strategist.ai.tools.standalone._eda_step_criterion import (
    WaitingPlacement,
    export_placement,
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
from strategist.ai.tools.standalone._eda_step_spec import (
    bind_the_export,
    restate_the_structure,
    scope_the_exported_criterion,
    spec_after_the_replacement,
    state_the_exported_step,
    structure_states_the_graph,
)
from strategist.ai.tools.standalone._eda_step_write import ExportJoin, export_write
from strategist.ai.tools.standalone._validation_helpers import validation_model_retry
from strategist.ai.tools.standalone.strategy_refusals import (
    departures_refused,
    operation_refused_message,
)
from strategist.domain.strategy.operational_spec import OperationalSpec
from strategist.domain.strategy.operations import GraphOperation
from strategist.domain.strategy.operations.apply import ApplyError
from strategist.domain.strategy.session import StrategyGraph
from strategist.domain.strategy.spec_hydration import criteria_listed_under
from strategist.services.eda.binding import read_analysis
from strategist.services.eda.steps import EdaStepPlan
from strategist.services.strategies.commit import (
    CommitResult,
    apply_operations_and_commit,
)
from strategist.services.strategies.data_marks import read_data_marks
from strategist.services.strategies.organism_params import step_dataset_organisms
from strategist.services.strategies.record_classes import search_record_types


def _state_the_export(
    ctx: RunContext[LeadDeps],
    graph: StrategyGraph,
    plan: EdaStepPlan,
    waiting: WaitingPlacement | None,
) -> None:
    """Bind the waiting criterion the export is, or state the step it added."""
    if waiting is None:
        state_the_exported_step(ctx, graph, plan.node, plan.binding)
        return
    bind_the_export(ctx.deps.state.domain, plan.node, plan.binding)


async def _list_the_classes(ctx: RunContext[LeadDeps]) -> None:
    domain = ctx.deps.state.domain
    if domain.operational_spec is None:
        return
    named = [c.search_name for c in domain.operational_spec.criteria]
    domain.operational_spec = criteria_listed_under(
        domain.operational_spec, await search_record_types(ctx.deps.site_id, named)
    )


async def create_eda_step(
    ctx: RunContext[LeadDeps],
    *,
    placement: ExportPlacement | None = None,
    volcano: VolcanoCut | None = None,
) -> ToolReturn[EdaStepCreated | ToolErrorPayload]:
    """Export the open EDA analysis into the researcher's strategy as a step.

    The step is an ordinary WDK step from then on: it combines, transforms,
    nests and saves like any other, and it appears in the strategy graph the
    researcher is looking at.

    Two exports, and ``volcano`` decides which:

    - The SUBSET's genes: leave ``volcano`` unset. Every gene in the filtered
      subset becomes a step. The subset needs a filter on the gene entity
      (``has_gene_id`` in describe_eda_study); a subset of samples selects no
      gene and is refused.
    - The genes passing a VOLCANO's thresholds: pass ``volcano`` with
      ``effect_size_threshold`` and ``significance_threshold``. The compute
      must already be complete - call run_eda_compute first and read its
      summary, so you know how many genes you are about to export.
      ``effect_direction`` selects a side by its group: a positive effect size
      is higher in group B (the comparison group) than in group A (the
      reference). ``upOnly`` keeps the genes higher in group B, ``downOnly``
      the genes higher in group A, and ``upAndDown`` (the default) both. A
      direction on an analysis with no computation is refused. The step is
      named by the genes it keeps, and the result's ``selection`` says it in
      the groups' labels: repeat it.

    A gene passes when the absolute effect size is at or above
    ``effect_size_threshold`` and the p-value is at or below
    ``significance_threshold``. Pass the number the researcher wrote: a fold
    they wrote ("1.5-fold") on a compute that names a log2 effect size binds at
    its log2, and ``guidance`` says so. Those are the same comparisons the plot uses, so
    the step's count matches the number you told the researcher.

    ``placement`` names where the step goes, by its ``kind``. Leave it unset to
    add the step as a new root.

    - ``{"kind": "criterion", "criterion_id": ...}``: a criterion the pinned
      route names as waiting for this analysis. The export becomes that
      criterion and takes the place the structure gives it, at any depth. It
      joins the steps the strategy already holds of the smallest branch that
      names the criterion, under that branch's operator and in the
      structure's order; ``join`` in the result names that step, the
      operator, the new combine and whether the export is its first input. An
      export on a dataset a criterion waits on without it is refused.
    - ``{"kind": "into_slot", "attach_to_step_id": ..., "slot": ...}``: wire
      the step into an existing combine. The slot must be free: a slot that
      already holds a step is refused, because the export would take that step
      off the strategy. Delete it first, or name the free slot.
    - ``{"kind": "replace", "replace_step_id": ...}``: put the export in the
      place of a step the strategy already holds: it takes that step's slot in
      its parent combine, or becomes the root when it replaces the root, and
      the replaced subtree leaves the strategy. Use it to recut an export of
      the open analysis: new thresholds or a new direction read the completed
      compute again, and new groups run ``run_eda_compute`` first. That recut
      is the change the researcher asked for, so it needs no card. Use it also
      for a step this analysis states better.
    - ``{"kind": "beside_root", "operator": ...}``: join the export to the
      strategy the researcher already has: the export is added and a new
      combine over the old root and the export becomes the root, which is how
      a step is added to a result. INTERSECT keeps the genes both hold, UNION
      keeps either, MINUS drops the export's genes from the result. It needs a
      strategy with one root.

    Available once ``preview_eda_subset`` has counted the open analysis, on
    this message or an earlier one, so the number you export is one the conversation
    measured.

    Args:
        ctx: Agent run context.
        placement: Where the step goes; unset adds it as a new root.
        volcano: The volcano cut to export; unset exports the subset.
    """
    opened = await _open_the_export(ctx, volcano, placement)
    cut, graph, replace_step_id = opened.cut, opened.graph, opened.replace_step_id
    plan = cut.plan
    node = plan.node
    spec = ctx.deps.state.domain.operational_spec
    waiting = export_placement(
        spec, graph, placement, dataset_id=cut.binding.dataset_id
    )
    if waiting is not None:
        plan = replace(plan, node=node.model_copy(update={"id": waiting.criterion_id}))
        node = plan.node
    write = export_write(
        ctx,
        graph,
        node,
        placement=placement,
        join=None if waiting is None else waiting.join,
    )

    restate = structure_states_the_graph(ctx, graph)
    stated = (
        spec
        if replace_step_id is None
        else spec_after_the_replacement(ctx, graph, node, replace_step_id, plan.binding)
    )

    result = await _commit_the_export(ctx, stated, plan, write.ops)
    if replace_step_id is None:
        _state_the_export(ctx, graph, plan, waiting)
    else:
        ctx.deps.state.domain.operational_spec = stated
    if restate:
        restate_the_structure(ctx, graph)
    scope_the_exported_criterion(
        ctx,
        node.id,
        await step_dataset_organisms(
            ctx.deps.site_id, node.search_name, node.parameters
        ),
    )
    await _list_the_classes(ctx)
    the_strategy_now_answers_to(
        ctx.deps.state, ctx.deps.state.domain.operational_spec, graph
    )
    ctx.deps.state.domain.data_marks = await read_data_marks(
        ctx.deps.site_id, [ctx.deps.state.domain.operational_spec]
    )
    return opened.landed(ctx, replace(cut, plan=plan), result, write.join)


async def export_the_analysis(
    ctx: RunContext[LeadDeps],
    *,
    placement: StrategyPlacement | None = None,
    volcano: VolcanoCut | None = None,
) -> ToolReturn[EdaStepCreated | ToolErrorPayload]:
    opened = await _open_the_export(ctx, volcano, placement)
    plan = opened.cut.plan
    write = export_write(ctx, opened.graph, plan.node, placement=placement, join=None)
    result = await _commit_the_export(ctx, None, plan, write.ops)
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
    placement: ExportPlacement | None,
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
    thresholds, plan, rescaled = await the_cut(
        binding, analysis, volcano, ctx.deps.state.domain
    )
    return ExportCut(
        binding=binding,
        plan=plan,
        thresholds=thresholds,
        rescaled=rescaled,
        comparison=compared_groups(analysis, thresholds),
    )


async def _commit_the_export(
    ctx: RunContext[LeadDeps],
    stated: OperationalSpec | None,
    plan: EdaStepPlan,
    ops: Sequence[GraphOperation],
) -> CommitResult:
    deps = export_context(ctx, stated, {plan.node.id: plan.stamped})
    try:
        with departures_refused():
            return await apply_operations_and_commit(deps=deps, ops=ops)
    except ValidationError as exc:
        raise validation_model_retry(exc, searchName=plan.node.search_name) from exc
    except ApplyError as exc:
        msg = operation_refused_message(str(exc), wrote="export")
        raise ModelRetry(msg) from exc
