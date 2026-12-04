"""A write into an input slot never takes the step that slot holds off the tree,
and no step carries a placeholder name."""

from __future__ import annotations

from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass

from veupathdb.domain.strategy import (
    COMBINE_SEARCH_NAME,
    StrategyStep,
    subtree_ids,
)

from strategist.domain.strategy.operations import GraphOperation
from strategist.domain.strategy.session import StrategyGraph

__all__ = [
    "SlotWrite",
    "evicted_by",
    "overwritten_slot",
    "placeholder_names",
]

_SENTINEL_MARK = "__"
_SHORTEST_SENTINEL = 5


@dataclass(frozen=True)
class SlotWrite:
    """The step an operation overwrites in one input slot."""

    target_step_id: str
    slot: str
    occupant_step_id: str


def overwritten_slot(graph: StrategyGraph, op: GraphOperation) -> SlotWrite | None:
    """The step this operation is about to overwrite in an input slot."""
    if op.kind == "addLeaf":
        attach = op.attach
        if attach.mode == "into-slot":
            return _held(graph.get_step(attach.target_step_id), attach.slot)
        return None
    if op.kind == "wireInput":
        return _held(graph.get_step(op.target_step_id), op.slot)
    return None


def _held(target: StrategyStep | None, slot: str) -> SlotWrite | None:
    if target is None:
        return None
    occupant = (
        target.primary_input_id if slot == "primary" else target.secondary_input_id
    )
    if occupant is None:
        return None
    return SlotWrite(target_step_id=target.id, slot=slot, occupant_step_id=occupant)


def evicted_by(
    graph: StrategyGraph,
    writes: Sequence[SlotWrite],
    *,
    was_reachable: Collection[str],
) -> SlotWrite | None:
    """The first write whose overwritten step is now off the tree and undeleted.

    A step that leaves the tree without a delete is lost with no record of the
    loss, so the write that overwrote its slot is refused instead.
    """
    reachable = set(subtree_ids(graph.primary_root_id() or "", graph.steps))
    for write in writes:
        occupant = write.occupant_step_id
        if (
            occupant in was_reachable
            and occupant in graph.steps
            and occupant not in reachable
        ):
            return write
    return None


def placeholder_names(names: Iterable[str]) -> tuple[str, ...]:
    """The sentinel search names among these, besides the combine one.

    A WDK search name never takes the ``__name__`` form, so a step that carries
    one holds a placeholder from the payload instead of a search.
    """
    return tuple(sorted({name for name in names if _is_sentinel(name)}))


def _is_sentinel(name: str) -> bool:
    if name == COMBINE_SEARCH_NAME:
        return False
    return (
        name.startswith(_SENTINEL_MARK)
        and name.endswith(_SENTINEL_MARK)
        and len(name) >= _SHORTEST_SENTINEL
    )
