from __future__ import annotations

from collections.abc import Sequence

from pydantic_ai.exceptions import ModelRetry
from veupathdb.domain.strategy import COMBINE_SEARCH_NAME
from veupathdb.errors import ValidationError
from veupathdb_mcp.catalog import ResolveContext

from strategist.ai.lead.delete_rules import (
    DeleteSurface,
    delete_resolution,
    refuse_a_delete_the_graph_cannot_place,
)
from strategist.ai.tools.standalone.stated_typing import (
    StatedAddCombineOp,
    StatedAddLeafOp,
    StatedOperation,
    StatedStepNode,
    StatedUpdateStepParamsOp,
    typed_operations,
    typed_tree,
)
from strategist.domain.follow_ups import STALE, FollowUpRow, RowOutcome
from strategist.domain.strategy.build_outcome import StepPushFailure, built_counts
from strategist.domain.strategy.operations import (
    AttachNewRoot,
    DeleteStepOp,
    GraphOperation,
    ReplaceSubtreeOp,
)
from strategist.domain.strategy.operations.apply import ApplyError
from strategist.domain.strategy.session import StrategyGraph
from strategist.domain.strategy.types import SyncStateProtocol
from strategist.services.strategies.commit import apply_operations_and_commit
from strategist.services.strategies.context import StrategyMutationContext
from strategist.services.strategies.spec_build import build_strategy_from_spec


def _stated_leaf(row: FollowUpRow) -> StatedStepNode:
    return StatedStepNode(
        search_name=row.search_name,
        parameters=row.parameters,
        display_name=row.display_name,
    )


def _stated_operations(row: FollowUpRow, graph: StrategyGraph) -> list[StatedOperation]:
    target = row.target_step_id or ""
    match row.kind:
        case "add_step":
            leaf = _stated_leaf(row)
            joined = StatedStepNode(
                search_name=COMBINE_SEARCH_NAME, operator=row.operator
            )
            return [
                StatedAddLeafOp(step=leaf, attach=AttachNewRoot()),
                StatedAddCombineOp(
                    step=joined, left_id=graph.primary_root_id() or "", right_id=leaf.id
                ),
            ]
        case "change_value":
            return [StatedUpdateStepParamsOp(step_id=target, parameters=row.parameters)]
        case _:
            msg = f"a {row.kind} row is a message and writes nothing"
            raise ApplyError(msg)


async def row_operations(
    row: FollowUpRow,
    graph: StrategyGraph,
    sync_state: SyncStateProtocol | None,
    about: ResolveContext,
) -> Sequence[GraphOperation]:
    target = row.target_step_id or ""
    match row.kind:
        case "replace_step":
            subtree = await typed_tree(about, _stated_leaf(row))
            return [ReplaceSubtreeOp(step_id=target, subtree=subtree)]
        case "remove_step":
            refuse_a_delete_the_graph_cannot_place(
                graph, sync_state, target, DeleteSurface.SINGLE
            )
            resolution = delete_resolution(graph, sync_state, target)
            return [DeleteStepOp(step_id=target, resolution=resolution)]
        case _:
            return await typed_operations(about, graph, _stated_operations(row, graph))


async def _written(
    row: FollowUpRow, graph: StrategyGraph, deps: StrategyMutationContext
) -> Sequence[StepPushFailure]:
    about = ResolveContext(site_id=deps.site_id, message=deps.user_prompt)
    if row.kind == "add_step" and not graph.steps:
        root = await typed_tree(about, _stated_leaf(row))
        return (await build_strategy_from_spec(deps=deps, root=root)).failed_steps
    sync_state = deps.strategy_session.sync_state
    ops = await row_operations(row, graph, sync_state, about)
    return (await apply_operations_and_commit(deps=deps, ops=ops)).failures


async def apply_the_row(
    row: FollowUpRow, graph: StrategyGraph, deps: StrategyMutationContext
) -> RowOutcome:
    if row.stale_against(graph.steps):
        return RowOutcome.refused(row, STALE)
    try:
        failures = await _written(row, graph, deps)
    except (ModelRetry, ApplyError, ValidationError) as exc:
        return RowOutcome.refused(row, str(exc))
    if failures:
        return RowOutcome.refused(
            row, "; ".join(f"{f.step_id}: {f.error}" for f in failures)
        )
    counts = built_counts(graph, deps.strategy_session.sync_state)
    return RowOutcome(applied=True, row=row, count=counts.root_count)
