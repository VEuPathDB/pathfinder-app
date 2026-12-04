"""An expanded saved strategy is edited in place, however it is wrapped."""

from __future__ import annotations

from uuid import uuid4

import pytest
from pydantic import JsonValue
from veupathdb.domain.strategy import (
    COMBINE_SEARCH_NAME,
    CombineOp,
    StrategyStepNode,
    clone_with_fresh_ids,
    walk,
)

from strategist.ai.agents.state import AgentToolState
from strategist.ai.graph.runtime import AgentDeps
from strategist.ai.graph.turn_records import TurnMarkers
from strategist.ai.tools.standalone.strategy_edits import replace_subtree
from strategist.domain.strategy.combine_naming import combine_display_name
from strategist.tests._support.stated import stated_tree
from strategist.tests._support.tool_returns import returned

from ._strategy_edit_stubs import StubAPI, combine, ctx, install_stub_api, session_with

pytestmark = pytest.mark.unrecorded_searches("GenesByGoTerm", "GenesByInterpro")

_TEXT_NAME = "Text (product name, notes, etc.)"


def _names_written(api: StubAPI) -> list[str | None]:
    return [
        call.kwargs["spec"].custom_name
        for call in api.calls
        if call.name == "update_step_properties"
    ]


@pytest.fixture
def stub_api(monkeypatch: pytest.MonkeyPatch) -> StubAPI:
    return install_stub_api(monkeypatch)


def _saved_union() -> StrategyStepNode:
    """A saved strategy of two searches, its combine named as Strategist names it."""
    return combine(
        "saved_root",
        StrategyStepNode(id="saved_a", search_name="GenesByGoTerm"),
        StrategyStepNode(id="saved_b", search_name="GenesByText"),
        op=CombineOp.UNION,
    ).model_copy(update={"display_name": "Union"})


def _over_a_saved_strategy() -> StrategyStepNode:
    """An InterPro leaf intersected with a saved strategy of two searches."""
    return StrategyStepNode(
        search_name=COMBINE_SEARCH_NAME,
        operator=CombineOp.INTERSECT,
        display_name=combine_display_name(CombineOp.INTERSECT),
        primary_input=StrategyStepNode(id="c1", search_name="GenesByInterpro"),
        secondary_input=_saved_as("c2"),
        expanded_strategy_id=999,
        expanded_name="kinases",
    )


def _saved_as(step_id: str) -> StrategyStepNode:
    return clone_with_fresh_ids(_saved_union()).model_copy(update={"id": step_id})


def _saved_strategy_deps() -> AgentDeps:
    built = _over_a_saved_strategy()
    wdk_ids = {node.id: 700 + i for i, node in enumerate(walk(built))}
    return AgentDeps(
        site_id="plasmodb",
        strategy_session=session_with(built, wdk_ids),
        conversation_id=uuid4(),
        agent_state=AgentToolState(),
        turn_markers=TurnMarkers(),
    )


class TestASavedStrategyReference:
    async def test_a_valid_replacement_over_an_expansion_is_applied(
        self, stub_api: StubAPI
    ) -> None:
        deps = _saved_strategy_deps()
        graph = deps.strategy_session.graph
        assert graph is not None
        interpro = next(
            sid
            for sid, step in graph.steps.items()
            if step.search_name == "GenesByInterpro"
        )

        payload = returned(
            await replace_subtree(
                ctx(deps),
                interpro,
                stated_tree(
                    StrategyStepNode(id=interpro, search_name="GenesByInterpro")
                ),
            ),
            dict[str, JsonValue],
        )

        assert payload["ok"] is True
        assert len(graph.steps) == 5
        assert _names_written(stub_api) == [_TEXT_NAME]


def _only_saved_strategy_deps() -> AgentDeps:
    built = _saved_as("c1")
    wdk_ids = {node.id: 800 + i for i, node in enumerate(walk(built))}
    return AgentDeps(
        site_id="plasmodb",
        strategy_session=session_with(built, wdk_ids),
        conversation_id=uuid4(),
        agent_state=AgentToolState(),
        turn_markers=TurnMarkers(),
    )


class TestASavedStrategyWithNoCombineOverIt:
    async def test_a_valid_replacement_inside_the_expansion_is_applied(
        self, stub_api: StubAPI
    ) -> None:
        deps = _only_saved_strategy_deps()
        graph = deps.strategy_session.graph
        assert graph is not None
        assert len(graph.steps) == 3
        go_term = next(
            sid
            for sid, step in graph.steps.items()
            if step.search_name == "GenesByGoTerm"
        )

        payload = returned(
            await replace_subtree(
                ctx(deps),
                go_term,
                stated_tree(
                    StrategyStepNode(
                        id=go_term,
                        search_name="GenesByGoTerm",
                        display_name="protein kinase activity",
                    )
                ),
            ),
            dict[str, JsonValue],
        )

        assert payload["ok"] is True
        assert len(graph.steps) == 3
        assert graph.steps[go_term].display_name == "protein kinase activity"
        assert [c.name for c in stub_api.calls] == ["update_step_properties"] * 2
        assert set(_names_written(stub_api)) == {"protein kinase activity", _TEXT_NAME}
