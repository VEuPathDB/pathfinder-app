from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError
from pydantic_ai.toolsets.function import FunctionToolset
from veupathdb.domain.strategy import CombineOp, StepKind

from strategist.ai.graph.runtime import AgentDeps
from strategist.ai.tools.standalone.strategy import apply_operations
from strategist.domain.strategy.revision import strategy_revision

from ._strategy_edit_stubs import StubAPI, ctx, install_stub_api, leaf, seed

_THE_NEW_CRITERION = {
    "kind": "addLeaf",
    "step": {"id": "step_trophozoite_expression", "searchName": "GenesByTaxon"},
    "attach": {"mode": "new-root"},
}

_THE_JOIN = {
    "kind": "addCombine",
    "step": {"operator": "INTERSECT"},
    "leftId": "step_00a9efce",
    "rightId": "step_trophozoite_expression",
}


@pytest.fixture
def stub_api(monkeypatch: pytest.MonkeyPatch) -> StubAPI:
    return install_stub_api(monkeypatch)


async def _sent(deps: AgentDeps, *payloads: dict[str, Any]) -> None:
    graph = deps.strategy_session.graph
    assert graph is not None
    tools = await FunctionToolset[AgentDeps]([apply_operations]).get_tools(ctx(deps))
    args = tools["apply_operations"].args_validator.validate_python(
        {
            "base_revision": strategy_revision(graph.to_strategy_ast()),
            "operations": list(payloads),
        }
    )
    await apply_operations(ctx(deps), **args)


async def test_a_new_leaf_joins_the_root_under_the_stated_operator(
    stub_api: StubAPI,
) -> None:
    deps = seed(leaf("step_00a9efce"), {"step_00a9efce": 101})

    await _sent(deps, _THE_NEW_CRITERION, _THE_JOIN)

    graph = deps.strategy_session.graph
    assert graph is not None
    root = graph.steps[graph.primary_root_id() or ""]
    assert (root.kind, root.operator, root.search_name) == (
        StepKind.COMBINE,
        CombineOp.INTERSECT,
        None,
    )
    assert (root.primary_input_id, root.secondary_input_id) == (
        "step_00a9efce",
        "step_trophozoite_expression",
    )
    assert stub_api.created_searches() == ["GenesByTaxon"]
    assert [(left, op) for left, _, op in stub_api.combines()] == [(101, "INTERSECT")]


async def test_a_join_with_no_operator_is_refused_by_its_shape(
    stub_api: StubAPI,
) -> None:
    deps = seed(leaf("step_00a9efce"), {"step_00a9efce": 101})
    unjoined = {**_THE_JOIN, "step": {}}

    with pytest.raises(ValidationError, match=r"addCombine\.step\.operator"):
        await _sent(deps, _THE_NEW_CRITERION, unjoined)

    assert stub_api.calls == []
