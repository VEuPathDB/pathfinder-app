from __future__ import annotations

from collections.abc import Sequence

from pydantic_ai.exceptions import ModelRetry
from veupathdb.domain.strategy import (
    COMBINE_SEARCH_NAME,
    StepKind,
    StrategyStepNode,
    generate_step_id,
)
from veupathdb.errors import ValidationError
from veupathdb_mcp.catalog import ResolveContext

from strategist.ai.lead._delete_rules import (
    DeleteSurface,
    delete_resolution,
    refuse_a_delete_the_graph_cannot_place,
)
from strategist.ai.tools.standalone._stated_values import (
    StatedStepNode,
    typed_tree,
    typed_values,
)
from strategist.domain.follow_ups import STALE, FollowUpRow, RowOutcome
from strategist.domain.strategy.build_outcome import StepPushFailure, built_counts
from strategist.domain.strategy.operations import (
    AddCombineOp,
    AddLeafOp,
    AttachNewRoot,
    DeleteStepOp,
    GraphOperation,
    ReplaceSubtreeOp,
    UpdateStepParamsOp,
)
from strategist.domain.strategy.operations.apply import ApplyError
from strategist.domain.strategy.session import StrategyGraph
from strategist.domain.strategy.types import SyncStateProtocol
from strategist.services.strategies.commit import apply_operations_and_commit
from strategist.services.strategies.context import StrategyMutationContext
from strategist.services.strategies.spec_build import build_strategy_from_spec


async def _stated_leaf(about: ResolveContext, row: FollowUpRow) -> StrategyStepNode:
    return await typed_tree(
        about,
        StatedStepNode(
            search_name=row.search_name,
            parameters=row.parameters,
            display_name=row.display_name,
        ),
    )


async def row_operations(
    row: FollowUpRow,
    graph: StrategyGraph,
    sync_state: SyncStateProtocol | None,
    about: ResolveContext,
) -> list[GraphOperation]:
    target = row.target_step_id or ""
    match row.kind:
        case "add_step":
            leaf = await _stated_leaf(about, row)
            joined = StrategyStepNode(
                id=generate_step_id(),
                search_name=COMBINE_SEARCH_NAME,
                operator=row.operator,
            )
            return [
                AddLeafOp(step=leaf, attach=AttachNewRoot()),
                AddCombineOp(
                    step=joined, left_id=graph.primary_root_id() or "", right_id=leaf.id
                ),
            ]
        case "replace_step":
            subtree = await _stated_leaf(about, row)
            return [ReplaceSubtreeOp(step_id=target, subtree=subtree)]
        case "remove_step":
            refuse_a_delete_the_graph_cannot_place(
                graph, sync_state, target, DeleteSurface.LEAD
            )
            resolution = delete_resolution(graph, sync_state, target)
            return [DeleteStepOp(step_id=target, resolution=resolution)]
        case "change_value":
            step = graph.steps[target]
            if step.kind is not StepKind.SEARCH:
                msg = f"{target} is a {step.kind.value} step and takes no values"
                raise ApplyError(msg)
            values = await typed_values(
                about, step.search_name or "", row.parameters, bound=step.parameters
            )
            return [UpdateStepParamsOp(step_id=target, parameters=dict(values))]
        case _:
            msg = f"a {row.kind} row is a message and writes nothing"
            raise ApplyError(msg)


async def _written(
    row: FollowUpRow, graph: StrategyGraph, deps: StrategyMutationContext
) -> Sequence[StepPushFailure]:
    about = ResolveContext(site_id=deps.site_id, message=deps.user_prompt)
    if row.kind == "add_step" and not graph.steps:
        root = await _stated_leaf(about, row)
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
