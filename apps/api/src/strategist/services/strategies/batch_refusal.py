"""Why the tree a batch leaves behind is refused, or nothing."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from veupathdb.domain.strategy import subtree_ids

from strategist.domain.refusal import Check, Problems, RefusalKey
from strategist.domain.strategy.session import StrategyGraph
from strategist.domain.strategy.slot_writes import SlotWrite, evicted_by


@dataclass(frozen=True)
class EntryState:
    reachable: set[str]


def entry_state(graph: StrategyGraph) -> EntryState:
    return EntryState(
        reachable=set(subtree_ids(graph.primary_root_id() or "", graph.steps))
    )


def _eviction_message(write: SlotWrite) -> str:
    return (
        f"the {write.slot} input of {write.target_step_id} holds "
        f"{write.occupant_step_id}, and this batch overwrites it, so "
        f"{write.occupant_step_id} would leave the strategy without being "
        f"deleted. Delete that step first, or keep it wired into the tree"
    )


def refusal_after_the_batch(
    *,
    graph: StrategyGraph,
    entry: EntryState,
    slot_writes: Sequence[SlotWrite],
) -> Problems:
    eviction = evicted_by(graph, slot_writes, was_reachable=entry.reachable)
    if eviction is None:
        return Problems()
    occupant = graph.get_step(eviction.occupant_step_id)
    return Problems.one(
        RefusalKey(check=Check.THE_SLOT_TO_ITS_STEP), _eviction_message(eviction)
    ).under(
        criterion=eviction.occupant_step_id,
        search="" if occupant is None else occupant.search_name or "",
    )
