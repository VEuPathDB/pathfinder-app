from __future__ import annotations

from datetime import date

import pytest
from veupathdb.domain.parameters import InputDatasetValue, ParamValue, StringValue

from strategist.domain.strategy.computed_groups import SNAPSHOT_NOTE, HeldComparison
from strategist.domain.strategy.operational_spec import (
    BoundValue,
    Criterion,
    OperationalSpec,
)
from strategist.domain.strategy.session import StrategyGraph, StrategySession
from strategist.services.strategies import _tree_write, commit_tree, tree_build
from strategist.services.strategies.context import StrategyMutationContext
from strategist.services.strategies.sync_state import WDKSyncState
from strategist.services.strategies.tree_build import build_the_tree
from strategist.tests._support.computed_comparison import PATTERN, held_comparison
from strategist.tests._support.wdk_write_stubs import put_the_graph
from strategist.tests.unit.ai.tools._strategy_edit_stubs import (
    StubAPI,
    combine,
    install_stub_api,
    leaf,
    session_with,
)

_DATASET = "202394260"
_MINE = "Groups for the grant figure."
_IDS = {"step_a": 440537303, "step_b": 440537313, "step_join": 440537323}


def _spec(value: ParamValue) -> OperationalSpec:
    return OperationalSpec(
        criteria=[
            Criterion(
                id="c_groups",
                text="groups with more proteins per genome in the left set",
                search_name="GroupsByNameList",
                resolved_params={
                    "group_names": BoundValue(value=value, source="chosen")
                },
            )
        ]
    )


def _held(dataset_id: str | None) -> dict[str, HeldComparison]:
    held = held_comparison(PATTERN, date(2026, 10, 25)).model_copy(
        update={"dataset_id": dataset_id}
    )
    return {held.handle: held}


_SAVED = _spec(InputDatasetValue(dataset_id=_DATASET))


async def test_the_build_creates_the_strategy_with_its_description(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    api = install_stub_api(monkeypatch)

    async def _quiet(*_args: object, **_kwargs: object) -> None:
        return None

    monkeypatch.setattr(tree_build, "defer_the_gene_set_refresh", _quiet)
    monkeypatch.setattr(commit_tree, "put_the_tree", _tree_write.put_the_tree)
    graph = StrategyGraph("g1", "Groups", "plasmodb")
    graph.record_type = "transcript"
    session = StrategySession(site_id="plasmodb")
    session.graph = graph

    await build_the_tree(
        deps=StrategyMutationContext(site_id="plasmodb", strategy_session=session),
        root=leaf("step_a", {"organism": StringValue(value="P. falciparum 3D7")}),
        description=SNAPSHOT_NOTE,
    )

    assert [c.kwargs["description"] for c in api.named("create_strategy")] == [
        SNAPSHOT_NOTE
    ]


async def _pushed(
    monkeypatch: pytest.MonkeyPatch, api: StubAPI, state: WDKSyncState
) -> list[object]:
    monkeypatch.setattr(commit_tree, "get_strategy_api", lambda _site: api)
    session = session_with(combine("step_join", leaf("step_a"), leaf("step_b")), _IDS)
    assert session.graph is not None
    session.graph.description = SNAPSHOT_NOTE
    session.graph.name = "G"
    for step in session.graph.steps.values():
        step.record_class = "transcript"
    api.holds(session.graph.steps, state)
    await put_the_graph(session.graph, state, "plasmodb")
    return [c.kwargs["description"] for c in api.named("create_strategy")]


async def test_a_first_push_sends_the_graphs_description(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    state = WDKSyncState(wdk_step_ids=dict(_IDS))

    assert await _pushed(monkeypatch, StubAPI(), state) == [SNAPSHOT_NOTE]
