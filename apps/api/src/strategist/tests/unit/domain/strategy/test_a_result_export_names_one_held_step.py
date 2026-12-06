from __future__ import annotations

from veupathdb.wdk import WDKStepTree

from strategist.domain.strategy.session import NoResultStep, StrategySession
from strategist.services.strategies.sync_state import ensure_sync_state
from strategist.tests.unit.ai._single_turns import held_strategy


def _rooted() -> StrategySession:
    session = held_strategy()
    ensure_sync_state(session).wdk_step_tree = WDKStepTree(step_id=300)
    return session


def test_a_named_step_the_strategy_holds_is_the_result_step() -> None:
    assert _rooted().result_step(100) == 100


def test_with_no_step_named_the_root_is_the_result_step() -> None:
    assert _rooted().result_step(None) == 300


def test_a_step_the_strategy_does_not_hold_is_refused_by_name() -> None:
    assert _rooted().result_step(999) == NoResultStep(
        title="step is not in this conversation",
        detail="Step 999 is not a step of this strategy. It holds 100, 200, 300.",
    )


def test_a_pushed_step_the_graph_dropped_is_not_held() -> None:
    session = _rooted()
    graph = session.graph
    assert graph is not None
    del graph.steps["a"]

    assert (session.held_wdk_step(100), session.held_wdk_step(200)) == (
        None,
        graph.steps["b"],
    )


def test_a_strategy_with_no_step_on_the_site_has_no_result_step() -> None:
    assert StrategySession("plasmodb").result_step(None) == NoResultStep(
        title="conversation has no built result",
        detail=(
            "The strategy of this conversation has no step on the site yet, "
            "so it has no result to read or export."
        ),
    )
