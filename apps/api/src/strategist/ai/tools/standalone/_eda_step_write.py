"""Where an exported EDA step lands in the strategy, as graph operations."""

from __future__ import annotations

from typing import NamedTuple

from pydantic_ai import RunContext
from pydantic_ai.exceptions import ModelRetry
from veupathdb.domain.strategy import (
    COMBINE_SEARCH_NAME,
    CombineOp,
    StrategyStep,
    StrategyStepNode,
    generate_step_id,
)
from veupathdb.model import CamelModel

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.tools.standalone._eda_step_arguments import (
    BesideRoot,
    InPlaceOf,
    IntoSlot,
    StrategyPlacement,
)
from strategist.ai.tools.standalone._step_read import held_step
from strategist.domain.strategy.operations import (
    AddCombineOp,
    AddLeafOp,
    GraphOperation,
)
from strategist.domain.strategy.operations.types import (
    AttachIntoSlot,
    AttachNewRoot,
    ReplaceSubtreeOp,
)
from strategist.domain.strategy.session import StrategyGraph


class ExportJoin(CamelModel):
    """The combine that joined an export to a step the strategy held."""

    combine_step_id: str
    operator: CombineOp
    joined_step_id: str


class ExportWrite(NamedTuple):
    """The operations the export lands as, and the join they may make."""

    ops: list[GraphOperation]
    join: ExportJoin | None = None


def _refuse_an_occupied_slot(
    ctx: RunContext[LeadDeps], target: StrategyStep, attach: AttachIntoSlot
) -> None:
    """An export fills a free slot, never one that already holds a step.

    A new step holds nothing, so filling an occupied slot would take the step
    that slot holds off the strategy with no delete and no record of the loss.
    """
    occupant = (
        target.primary_input_id
        if attach.slot == "primary"
        else target.secondary_input_id
    )
    if occupant is None:
        return
    msg = (
        f"The {attach.slot} input of {attach.target_step_id} already holds "
        f"{occupant}. Exporting into it would "
        f"take {occupant} off the strategy, so nothing was added. Delete "
        f"{occupant} first, or name a slot that is free."
    )
    raise ModelRetry(msg)


def _the_root(graph: StrategyGraph) -> str:
    roots = sorted(graph.roots)
    if len(roots) != 1:
        msg = (
            f'A "beside_root" placement joins the export to one root, and this '
            f"strategy has {len(roots)}: {roots}. Build the strategy first, "
            f"or name the step to replace or the free slot to fill."
        )
        raise ModelRetry(msg)
    return roots[0]


def _root_write(
    graph: StrategyGraph, node: StrategyStepNode, operator: CombineOp
) -> ExportWrite:
    root = _the_root(graph)
    combine = AddCombineOp(
        step=StrategyStepNode(
            id=generate_step_id(),
            search_name=COMBINE_SEARCH_NAME,
            operator=operator,
        ),
        left_id=root,
        right_id=node.id,
    )
    return ExportWrite(
        ops=[AddLeafOp(step=node, attach=AttachNewRoot()), combine],
        join=ExportJoin(
            combine_step_id=combine.step.id,
            operator=operator,
            joined_step_id=root,
        ),
    )


def export_write(
    ctx: RunContext[LeadDeps],
    graph: StrategyGraph,
    node: StrategyStepNode,
    *,
    placement: StrategyPlacement | None,
) -> ExportWrite:
    """Add the export as a new step, join it to the root, or replace one."""
    match placement:
        case BesideRoot(operator=operator):
            return _root_write(graph, node, operator)
        case IntoSlot(attach_to_step_id=target, slot=slot):
            attach = AttachIntoSlot(target_step_id=target, slot=slot)
            _refuse_an_occupied_slot(ctx, held_step(graph, target), attach)
            return ExportWrite(ops=[AddLeafOp(step=node, attach=attach)])
        case InPlaceOf(replace_step_id=replaced):
            held_step(graph, replaced)
            return ExportWrite(ops=[ReplaceSubtreeOp(step_id=replaced, subtree=node)])
        case _:
            return ExportWrite(ops=[AddLeafOp(step=node, attach=AttachNewRoot())])
