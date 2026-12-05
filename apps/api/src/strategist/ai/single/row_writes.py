from __future__ import annotations

from collections.abc import Mapping, Sequence

from pydantic_ai.exceptions import ModelRetry
from veupathdb.domain.strategy import CombineOp
from veupathdb.errors import ValidationError

from strategist.ai.lead.delete_rules import (
    delete_resolution,
    refuse_a_delete_the_graph_cannot_place,
)
from strategist.ai.tools.standalone.stated_typing import (
    StatedAddLeafOp,
    StatedOperation,
    StatedStepNode,
    StatedUpdateStepParamsOp,
    typed_operations,
    typed_tree,
)
from strategist.domain.follow_ups import STALE, FollowUpRow, RowOutcome
from strategist.domain.strategy.build_outcome import StepPushFailure, built_counts
from strategist.domain.strategy.expression_handles import StatedContext
from strategist.domain.strategy.operations import (
    AddCombineOp,
    AttachNewRoot,
    CombineStep,
    DeleteStepOp,
    GraphOperation,
    ReplaceSubtreeOp,
    UpdateStepMetaOp,
)
from strategist.domain.strategy.operations.apply import ApplyError
from strategist.domain.strategy.session import StrategyGraph
from strategist.domain.strategy.types import SyncStateProtocol
from strategist.services.strategies.commit import apply_operations_and_commit
from strategist.services.strategies.context import StrategyMutationContext
from strategist.services.strategies.tree_build import build_the_tree


def _stated_leaf(row: FollowUpRow) -> StatedStepNode:
    return StatedStepNode(
        search_name=row.search_name,
        parameters=row.parameters,
    )


def _stated_operations(row: FollowUpRow, graph: StrategyGraph) -> list[StatedOperation]:
    target = row.target_step_id or ""
    match row.kind, row.operator:
        case "add_step", CombineOp() as operator:
            leaf = _stated_leaf(row)
            return [
                StatedAddLeafOp(step=leaf, attach=AttachNewRoot()),
                AddCombineOp(
                    step=CombineStep(operator=operator),
                    left_id=graph.primary_root_id() or "",
                    right_id=leaf.id,
                ),
            ]
        case "change_value", _:
            values = StatedUpdateStepParamsOp(step_id=target, parameters=row.parameters)
            if row.step_name is None:
                return [values]
            return [
                values,
                UpdateStepMetaOp(step_id=target, display_name=row.step_name),
            ]
        case _:
            msg = f"a {row.kind} row is a message and writes nothing"
            raise ApplyError(msg)


async def row_operations(
    row: FollowUpRow,
    graph: StrategyGraph,
    sync_state: SyncStateProtocol | None,
    about: StatedContext,
) -> Sequence[GraphOperation]:
    target = row.target_step_id or ""
    match row.kind:
        case "replace_step":
            subtree = await typed_tree(about, _stated_leaf(row))
            return [ReplaceSubtreeOp(step_id=target, subtree=subtree)]
        case "remove_step":
            refuse_a_delete_the_graph_cannot_place(graph, sync_state, target)
            resolution = delete_resolution(graph, sync_state, target)
            return [DeleteStepOp(step_id=target, resolution=resolution)]
        case _:
            return await typed_operations(about, graph, _stated_operations(row, graph))


async def _written(
    row: FollowUpRow,
    graph: StrategyGraph,
    deps: StrategyMutationContext,
    written: Mapping[str, str],
) -> Sequence[StepPushFailure]:
    about = StatedContext.of(
        deps.site_id, deps.user_prompt, written=written, graph=graph
    )
    if row.kind == "add_step" and not graph.steps:
        root = await typed_tree(about, _stated_leaf(row))
        return (await build_the_tree(deps=deps, root=root)).failed_steps
    sync_state = deps.strategy_session.sync_state
    ops = await row_operations(row, graph, sync_state, about)
    return (await apply_operations_and_commit(deps=deps, ops=ops)).failures


async def apply_the_row(
    row: FollowUpRow,
    graph: StrategyGraph,
    deps: StrategyMutationContext,
    written: Mapping[str, str],
) -> RowOutcome:
    if row.stale_against(graph.steps):
        return RowOutcome.refused(row, STALE)
    try:
        failures = await _written(row, graph, deps, written)
    except (ModelRetry, ApplyError, ValidationError) as exc:
        return RowOutcome.refused(row, str(exc))
    if failures:
        return RowOutcome.refused(
            row, "; ".join(f"{f.step_id}: {f.error}" for f in failures)
        )
    counts = built_counts(graph, deps.strategy_session.sync_state)
    return RowOutcome(applied=True, row=row, count=counts.root_count)
