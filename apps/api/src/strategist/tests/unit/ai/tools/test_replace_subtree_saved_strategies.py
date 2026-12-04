"""A saved strategy is the one criterion that references it, however it is wrapped."""

from __future__ import annotations

from uuid import uuid4

import pytest
from pydantic import JsonValue
from pydantic_ai.exceptions import ModelRetry
from veupathdb.domain.strategy import CombineOp, StrategyStepNode, walk

from strategist.ai.agents.state import AgentToolState
from strategist.ai.graph.runtime import AgentDeps
from strategist.ai.graph.turn_records import TurnMarkers
from strategist.ai.tools.standalone.strategy_edits import replace_subtree
from strategist.domain.strategy.operational_spec import (
    Criterion,
    OperationalSpec,
    SpecStructure,
    StructureNode,
)
from strategist.domain.strategy.saved_strategy_ref import SavedStrategyRef
from strategist.domain.strategy.spec_tree import (
    build_step_tree,
)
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


def _saved_strategy_spec() -> OperationalSpec:
    """An InterPro leaf intersected with a saved strategy of two searches."""
    saved = _saved_union()
    return OperationalSpec(
        goal="kinases",
        criteria=[
            Criterion(
                id="c1", text="InterPro kinase domain", search_name="GenesByInterpro"
            ),
            Criterion(
                id="c2",
                text="the saved kinase strategy",
                saved_strategy_ref=SavedStrategyRef(
                    conversation_id="conv",
                    name="kinases",
                    wdk_strategy_id=999,
                    step_count=3,
                    subtree=saved,
                ),
            ),
        ],
        structure=SpecStructure(
            root=StructureNode(
                kind="combine",
                operator=CombineOp.INTERSECT,
                inputs=[
                    StructureNode(kind="leaf", criterion_id="c1"),
                    StructureNode(kind="leaf", criterion_id="c2"),
                ],
            )
        ),
    )


def _saved_strategy_deps() -> AgentDeps:
    spec = _saved_strategy_spec()
    built = build_step_tree(spec)
    wdk_ids = {node.id: 700 + i for i, node in enumerate(walk(built))}
    return AgentDeps(
        site_id="plasmodb",
        strategy_session=session_with(built, wdk_ids),
        conversation_id=uuid4(),
        agent_state=AgentToolState(operational_spec_draft=spec),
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

    async def test_a_replacement_that_drops_the_expansion_is_refused(
        self, stub_api: StubAPI
    ) -> None:
        deps = _saved_strategy_deps()
        graph = deps.strategy_session.graph
        assert graph is not None
        root_id = graph.primary_root_id()
        assert root_id is not None
        saved_root = graph.steps[root_id].secondary_input_id
        assert saved_root is not None

        with pytest.raises(ModelRetry) as excinfo:
            await replace_subtree(
                ctx(deps),
                root_id,
                stated_tree(
                    StrategyStepNode(id="step_only", search_name="GenesByInterpro")
                ),
            )

        assert saved_root in str(excinfo.value)
        assert "the saved kinase strategy" in str(excinfo.value)
        assert len(graph.steps) == 5
        assert stub_api.calls == []


def _only_saved_strategy_spec() -> OperationalSpec:
    """One criterion, a saved strategy of two searches, with no combine over it."""
    saved = _saved_union()
    return OperationalSpec(
        goal="the saved kinases",
        criteria=[
            Criterion(
                id="c1",
                text="the saved kinase strategy",
                saved_strategy_ref=SavedStrategyRef(
                    conversation_id="conv",
                    name="kinases",
                    wdk_strategy_id=999,
                    step_count=3,
                    subtree=saved,
                ),
            ),
        ],
        structure=SpecStructure(root=StructureNode(kind="leaf", criterion_id="c1")),
    )


def _only_saved_strategy_deps() -> AgentDeps:
    spec = _only_saved_strategy_spec()
    built = build_step_tree(spec)
    wdk_ids = {node.id: 800 + i for i, node in enumerate(walk(built))}
    return AgentDeps(
        site_id="plasmodb",
        strategy_session=session_with(built, wdk_ids),
        conversation_id=uuid4(),
        agent_state=AgentToolState(operational_spec_draft=spec),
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

    async def test_a_replacement_that_drops_the_expansion_is_refused(
        self, stub_api: StubAPI
    ) -> None:
        deps = _only_saved_strategy_deps()
        graph = deps.strategy_session.graph
        assert graph is not None
        root_id = graph.primary_root_id()
        assert root_id is not None

        with pytest.raises(ModelRetry) as excinfo:
            await replace_subtree(
                ctx(deps),
                root_id,
                stated_tree(
                    StrategyStepNode(id="step_only", search_name="GenesByInterpro")
                ),
            )

        message = str(excinfo.value)
        assert root_id in message
        assert "the saved kinase strategy" in message
        assert len(graph.steps) == 3
        assert stub_api.calls == []
