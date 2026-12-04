"""Which step a delete may re-wire, how, and the two calls it refuses.

Every delete surface reads these, so the two tools answer one question one
way.
"""

from __future__ import annotations

from copy import deepcopy
from enum import StrEnum

from assistant_core.capabilities.refused_calls import CallRefused
from assistant_core.graph.tool_summary import count_noun
from pydantic_ai.exceptions import ModelRetry
from veupathdb.domain.strategy import StepKind, subtree_ids

from strategist.ai.graph.turn_records import TurnMarkers
from strategist.domain.strategy.operations.apply import ApplyError, apply_operation
from strategist.domain.strategy.operations.types import DeleteResolution, DeleteStepOp
from strategist.domain.strategy.session import StrategyGraph, strategy_root_id
from strategist.domain.strategy.types import SyncStateProtocol


def steps_outside_the_strategy(
    graph: StrategyGraph, sync_state: SyncStateProtocol | None
) -> list[str]:
    """Every step the strategy does not reach, oldest id first.

    A thread that holds several roots and whose push named none of them has no
    strategy for a step to be outside of, so it reports nothing.
    """
    root = strategy_root_id(graph, sync_state)
    if root is None:
        return []
    reachable = set(subtree_ids(root, graph.steps))
    return sorted(step_id for step_id in graph.steps if step_id not in reachable)


class DeleteSurface(StrEnum):
    """Which caller asked, because they hold different tools."""

    LEAD = "lead"
    BUILDING = "building"
    SINGLE = "single"


def _the_way_to_clear(surface: DeleteSurface) -> str:
    """How this caller removes every step, since no single delete does."""
    match surface:
        case DeleteSurface.LEAD:
            return "call clear_strategy to remove every step of the conversation"
        case DeleteSurface.SINGLE:
            return (
                "call clear_strategy to remove every step, which the researcher "
                "approves first"
            )
        case DeleteSurface.BUILDING:
            return "stop and report it to the Lead, which can clear the strategy"


def roots_by_size(graph: StrategyGraph) -> str:
    """Every root of the graph with the number of steps it holds, largest first."""
    ranked = sorted(
        ((graph.subtree_size(step_id), step_id) for step_id in graph.roots),
        key=lambda root: (-root[0], root[1]),
    )
    return ", ".join(
        f"{step_id} ({count_noun(size, 'step')})" for size, step_id in ranked
    )


def refuse_a_delete_the_graph_cannot_place(
    graph: StrategyGraph,
    sync_state: SyncStateProtocol | None,
    step_id: str,
    surface: DeleteSurface,
) -> None:
    """Refuse the delete whose outcome this thread does not determine.

    A delete no re-wiring of the graph performs is the algebra's own refusal
    and every surface reads it there. Which root the strategy is, on a thread
    that holds several and pushed none, is this surface's to answer, because
    it names the tools the caller holds.
    """
    _refuse_an_ambiguous_root(graph, sync_state, step_id, surface)


def _refuse_an_ambiguous_root(
    graph: StrategyGraph,
    sync_state: SyncStateProtocol | None,
    step_id: str,
    surface: DeleteSurface,
) -> None:
    """A root of a split thread no push named is not known to be the strategy's.

    Size is not identity, so a delete decided on the largest component can
    re-wire the leftover and take the strategy with it. A root that is one
    step takes only itself, so the approval names the whole effect and it
    goes.
    """
    step = graph.steps.get(step_id)
    if step is None or graph.parent_of(step_id) is not None:
        return
    if strategy_root_id(graph, sync_state) is not None:
        return
    if graph.subtree_size(step_id) == 1:
        return
    msg = (
        f"{step_id} is one of the {len(graph.roots)} roots this conversation holds, "
        f"and no push says which of them the strategy is: "
        f"{roots_by_size(graph)}. Nothing was removed. Name a step under the "
        f"one you mean, or {_the_way_to_clear(surface)}."
    )
    raise ModelRetry(msg)


def delete_resolution(
    graph: StrategyGraph, sync_state: SyncStateProtocol | None, step_id: str
) -> DeleteResolution:
    """How the tree is re-wired once the step goes.

    A transform, and a combine under one, leave the step they read standing
    where they stood. Any other step with a combine above it collapses that
    combine onto its sibling. The strategy's own root collapses onto its
    primary input when it is a combine, and any other root leaves with
    whatever hangs under it.
    """
    if _stands_its_input_in_its_place(graph, step_id):
        return DeleteResolution.PROMOTE_PRIMARY
    if graph.parent_of(step_id) is not None:
        return DeleteResolution.COLLAPSE_COMBINE
    step = graph.steps.get(step_id)
    is_combine = step is not None and step.kind is StepKind.COMBINE
    if is_combine and step_id == strategy_root_id(graph, sync_state):
        return DeleteResolution.COLLAPSE_COMBINE
    return DeleteResolution.DELETE_SUBTREE


def _stands_its_input_in_its_place(graph: StrategyGraph, step_id: str) -> bool:
    """Whether the step the deleted one reads takes the place it held.

    A transform carries one input, so nothing else can stand there; a combine
    under a transform leaves its secondary branch for the same reason.
    """
    step = graph.steps.get(step_id)
    if step is None or step.primary_input_id is None:
        return False
    if step.kind is StepKind.TRANSFORM:
        return True
    parent = graph.parent_of(step_id)
    return (
        step.kind is StepKind.COMBINE
        and parent is not None
        and parent[0].kind is StepKind.TRANSFORM
    )


def delete_cascade(
    graph: StrategyGraph, sync_state: SyncStateProtocol | None, step_id: str
) -> list[str]:
    """Every step the delete of ``step_id`` removes, read on a copy of the graph.

    A delete the graph refuses removes nothing.
    """
    op = DeleteStepOp(
        step_id=step_id, resolution=delete_resolution(graph, sync_state, step_id)
    )
    try:
        dropped = apply_operation(deepcopy(graph), op).dropped_step_ids
    except ApplyError:
        return []
    return sorted(set(dropped))


def leaves_no_step(
    graph: StrategyGraph, sync_state: SyncStateProtocol | None, step_id: str
) -> bool:
    return bool(graph.steps) and set(delete_cascade(graph, sync_state, step_id)) >= set(
        graph.steps
    )


def refuse_a_delete_the_card_did_not_list(
    markers: TurnMarkers,
    tool_call_id: str | None,
    graph: StrategyGraph,
    sync_state: SyncStateProtocol | None,
    step_id: str,
) -> None:
    """Refuse a delete that would remove other steps than its card listed.

    The strategy can change while the card waits, so the steps are computed
    again; a call no card listed is not held to one.
    """
    listed = markers.delete_cards.get(tool_call_id or "")
    if listed is None:
        return
    now = delete_cascade(graph, sync_state, step_id)
    if now != listed:
        msg = (
            f"The strategy changed while the card waited: deleting {step_id} now "
            f"removes {', '.join(now) or 'nothing'}, and the card listed "
            f"{', '.join(listed) or 'nothing'}. Nothing was removed. Call "
            f"delete_step again so its card lists what goes now."
        )
        raise CallRefused(msg)
