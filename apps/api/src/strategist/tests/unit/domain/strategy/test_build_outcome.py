from __future__ import annotations

from strategist.domain.strategy.build_outcome import (
    built_counts,
)
from strategist.domain.strategy.session import StrategyGraph
from strategist.services.strategies.sync_state import WDKSyncState


def _synced(counts: dict[str, int | None], refused: dict[str, str]) -> WDKSyncState:
    return WDKSyncState(
        wdk_step_ids={step_id: 900 + i for i, step_id in enumerate(counts)},
        step_counts=counts,
        wdk_push_errors=refused,
    )


def test_the_counts_are_the_sync_states_and_a_refused_step_has_none() -> None:
    graph = StrategyGraph("g1", "Test", "plasmodb")
    graph.roots = {"root"}
    counts = built_counts(
        graph, _synced({"leaf": 0, "refused": 12, "root": 440}, {"refused": "400"})
    )

    assert (
        dict(counts.by_step),
        counts.root_count,
        counts.zero_step_ids,
        counts.of("absent"),
    ) == ({"leaf": 0, "refused": None, "root": 440}, 440, ["leaf"], None)


def test_a_session_with_no_sync_state_holds_no_count() -> None:
    counts = built_counts(StrategyGraph("g1", "Test", "plasmodb"), None)

    assert (dict(counts.by_step), counts.root_count) == ({}, None)
