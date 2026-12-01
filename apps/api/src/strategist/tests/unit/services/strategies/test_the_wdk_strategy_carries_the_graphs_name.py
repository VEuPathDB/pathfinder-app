"""WDK holds the name the graph carries, and a push sends it when WDK lags.

The name WDK holds is read with the strategy before every push, so a rename
WDK did not take is sent again by the next push.
"""

from __future__ import annotations

import pytest
from veupathdb.domain.strategy import flatten_tree
from veupathdb.wdk import build_wdk_step_tree

from strategist.domain.strategy.operations import UpdateStrategyMetaOp
from strategist.domain.strategy.strategy_description import strategy_description
from strategist.services.strategies import commit_tree
from strategist.services.strategies.commit import apply_and_commit
from strategist.services.strategies.context import StrategyMutationContext
from strategist.services.strategies.reconcile import reconcile_sync_state_with_wdk
from strategist.services.strategies.sync_state import WDKSyncState, ensure_sync_state
from strategist.tests._support.wdk_write_stubs import put_the_graph
from strategist.tests.unit.ai.tools._strategy_edit_stubs import (
    StubAPI,
    combine,
    install_stub_api,
    leaf,
    session_with,
)

_WDK_STRATEGY = 42
_IDS = {"step_a": 440537303, "step_b": 440537313, "step_join": 440537323}


def _name_writes(api: StubAPI) -> list[tuple[object, object]]:
    return [
        (call.kwargs["step_tree"], call.kwargs["name"])
        for call in api.named("update_strategy")
    ]


async def test_the_read_before_a_push_records_the_name_wdk_holds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    api = StubAPI()
    state = WDKSyncState(wdk_step_ids={"step_a": 1}, wdk_strategy_id=_WDK_STRATEGY)
    api.holds(flatten_tree(leaf("step_a")), state, root_id="step_a", name="Test")

    await reconcile_sync_state_with_wdk(state, api)

    assert state.wdk_strategy_name == "Test"


async def _sync(
    monkeypatch: pytest.MonkeyPatch, state: WDKSyncState, name: str
) -> StubAPI:
    """Sync the two-search join under ``name`` against a recording WDK."""
    api = StubAPI()
    monkeypatch.setattr(commit_tree, "get_strategy_api", lambda _site: api)
    session = session_with(combine("step_join", leaf("step_a"), leaf("step_b")), _IDS)
    assert session.graph is not None
    session.graph.name = name
    for step in session.graph.steps.values():
        step.record_class = "transcript"
    api.holds(
        session.graph.steps,
        state,
        root_id="step_join",
        name=state.wdk_strategy_name or name,
        description=strategy_description(session.graph, "step_join"),
    )
    await put_the_graph(session.graph, state, "plasmodb")
    return api


def _pushed(held_name: str | None) -> WDKSyncState:
    """The state of a strategy WDK already holds with this tree."""
    root = combine("step_join", leaf("step_a"), leaf("step_b"))
    return WDKSyncState(
        wdk_step_ids=dict(_IDS),
        wdk_strategy_id=_WDK_STRATEGY,
        wdk_step_tree=build_wdk_step_tree(root, _IDS),
        wdk_strategy_name=held_name,
    )


class TestAnUnchangedTree:
    async def test_a_name_wdk_lags_on_is_sent_alone(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        state = _pushed("New Conversation")

        api = await _sync(monkeypatch, state, "Kinase hunt")

        assert _name_writes(api) == [(None, "Kinase hunt")]
        assert state.wdk_strategy_name == "Kinase hunt"

    async def test_a_name_wdk_holds_sends_nothing(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        api = await _sync(monkeypatch, _pushed("Kinase hunt"), "Kinase hunt")

        assert api.calls == []

    async def test_a_name_nobody_read_sends_nothing(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        api = await _sync(monkeypatch, _pushed(None), "Kinase hunt")

        assert api.calls == []


async def test_a_created_strategy_records_its_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    state = WDKSyncState(wdk_step_ids=dict(_IDS))

    api = await _sync(monkeypatch, state, "Kinase hunt")

    assert [call.kwargs["name"] for call in api.named("create_strategy")] == [
        "Kinase hunt"
    ]
    assert state.wdk_strategy_name == "Kinase hunt"


class TestTheFirstPush:
    """A graph with no name yet is created under the researcher's request."""

    async def _create(
        self, monkeypatch: pytest.MonkeyPatch, graph_name: str, user_prompt: str
    ) -> tuple[list[object], str]:
        api = StubAPI()
        monkeypatch.setattr(commit_tree, "get_strategy_api", lambda _site: api)
        root = combine("step_join", leaf("step_a"), leaf("step_b"))
        session = session_with(root, _IDS)
        assert session.graph is not None
        session.graph.name = graph_name
        session.graph.steps["step_join"].display_name = "Kinases and exported"
        for step in session.graph.steps.values():
            step.record_class = "transcript"
        state = WDKSyncState(wdk_step_ids=dict(_IDS))
        api.holds(session.graph.steps, state)
        await put_the_graph(
            session.graph,
            state,
            "plasmodb",
            user_prompt=user_prompt,
        )
        created = [call.kwargs["name"] for call in api.named("create_strategy")]
        return created, session.graph.name

    async def test_a_graph_with_no_name_takes_the_request(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        created, graph_name = await self._create(
            monkeypatch, "", "find kinases\n in P. falciparum"
        )

        assert (created, graph_name) == (
            ["find kinases in P. falciparum"],
            "find kinases in P. falciparum",
        )

    async def test_a_graph_with_a_name_keeps_it(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        created, graph_name = await self._create(
            monkeypatch, "Kinase hunt", "find kinases in P. falciparum"
        )

        assert (created, graph_name) == (["Kinase hunt"], "Kinase hunt")

    async def test_no_request_takes_the_root_steps_name(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        created, graph_name = await self._create(monkeypatch, "", "")

        assert (created, graph_name) == (
            ["Kinases and exported"],
            "Kinases and exported",
        )


async def test_a_renamed_strategy_sends_the_name_without_a_tree(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    api = install_stub_api(monkeypatch)
    root = combine("step_join", leaf("step_a"), leaf("step_b"))
    session = session_with(root, dict(_IDS))
    state = ensure_sync_state(session)
    state.wdk_step_tree = build_wdk_step_tree(root, _IDS)
    state.wdk_strategy_name = "New Conversation"
    assert session.graph is not None
    session.graph.steps["step_join"].display_name = "Intersect"

    await apply_and_commit(
        deps=StrategyMutationContext(site_id="plasmodb", strategy_session=session),
        op=UpdateStrategyMetaOp(name="Kinase hunt"),
    )

    assert _name_writes(api) == [(None, "Kinase hunt")]
    assert (session.graph.name, state.wdk_strategy_name) == (
        "Kinase hunt",
        "Kinase hunt",
    )
