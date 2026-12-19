"""Export the open study analysis into the researcher's strategy as a WDK step."""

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
from strategist.ai.tools.standalone._eda_step_arguments import (
    StrategyPlacement,
    replaced_step,
)
from strategist.ai.tools.standalone._eda_step_cut import export_cut
from strategist.ai.tools.standalone._eda_step_export import (
    EdaStepCreated,
    ExportCut,
    export_context,
    export_landed,
    the_graph,
)
from strategist.ai.tools.standalone._eda_step_guard import (
    refuse_a_recut_of_another_dataset,
)
from strategist.ai.tools.standalone._eda_step_write import ExportJoin, export_write
from strategist.ai.tools.standalone._validation_helpers import validation_model_retry
from strategist.ai.tools.standalone.strategy_refusals import (
    departures_refused,
    operation_refused_message,
)
from strategist.domain.eda_parts import VolcanoCut
from strategist.domain.strategy.operations import GraphOperation
from strategist.domain.strategy.operations.apply import ApplyError
from strategist.domain.strategy.session import StrategyGraph
from strategist.services.eda.steps import EdaStepPlan
from strategist.services.strategies.commit import (
    CommitResult,
    apply_operations_and_commit,
)

EXPORT_SUBSET_DESCRIPTION: Final = """\
Export the open study subset into the strategy as a WDK step.

Requires a filter on the gene entity. ``placement`` picks where it goes: unset adds a
new root, ``into_slot`` fills a free combine input, ``replace`` swaps an existing step
of the same dataset, and ``beside_root`` joins with the root (INTERSECT, UNION, MINUS)."""

EXPORT_DE_DESCRIPTION: Final = """\
Export genes passing a volcano cut on the open differential-expression comparison as a
WDK step.

``effect_size_threshold`` uses the compute's ``effectSizeLabel`` scale (e.g. 1 for
2-fold on log2). Set ``use_adjusted_p_value=True`` to threshold on adjusted p-value.
``effect_direction`` keeps ``upOnly`` (higher in group B), ``downOnly`` (higher in
group A), or ``upAndDown``. ``placement`` picks where it goes (unset, ``into_slot``,
``replace`` to recut the same study, or ``beside_root``)."""


async def export_study_subset(
    ctx: RunContext[LeadDeps],
    *,
    placement: StrategyPlacement | None = None,
) -> ToolReturn[EdaStepCreated | ToolErrorPayload]:
    return await export_the_analysis(ctx, placement=placement, volcano=None)


async def export_de_genes(
    ctx: RunContext[LeadDeps],
    *,
    volcano: VolcanoCut,
    placement: StrategyPlacement | None = None,
) -> ToolReturn[EdaStepCreated | ToolErrorPayload]:
    return await export_the_analysis(ctx, placement=placement, volcano=volcano)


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
    cut = await export_cut(ctx, volcano)
    graph = the_graph(ctx.deps.runtime.strategy_session)
    replace_step_id = replaced_step(placement)
    if replace_step_id is not None:
        refuse_a_recut_of_another_dataset(
            graph, replace_step_id, cut.binding.dataset_id
        )
    return _OpenedExport(cut=cut, graph=graph, replace_step_id=replace_step_id)


async def _commit_the_export(
    ctx: RunContext[LeadDeps],
    plan: EdaStepPlan,
    ops: Sequence[GraphOperation],
) -> CommitResult:
    deps = export_context(ctx, plan)
    try:
        with departures_refused():
            return await apply_operations_and_commit(deps=deps, ops=ops)
    except ValidationError as exc:
        raise validation_model_retry(exc, searchName=plan.node.search_name) from exc
    except ApplyError as exc:
        msg = operation_refused_message(str(exc), wrote="export")
        raise ModelRetry(msg) from exc
