from __future__ import annotations

import json
from dataclasses import replace
from typing import Any

import pytest
from veupathdb.domain.parameters import StringValue
from veupathdb.domain.strategy import CombineOp, StrategyStepNode

from strategist.domain.strategy.session import StrategyGraph
from strategist.services.eda.analysis_document import analysis_documents
from strategist.services.eda.analysis_kinds import AnalysisDocumentError
from strategist.services.eda.export import eda_step_request
from strategist.services.strategies import tree_build
from strategist.services.strategies.context import StrategyMutationContext
from strategist.services.strategies.tree_build import build_the_tree
from strategist.tests._support.eda_step_doubles import (
    DE_DATASET,
    de_analysis,
    sample_filter,
)
from strategist.tests.unit.services.strategies.test_one_commit_path_writes_a_strategy import (
    Env,
    new_thread,
)

pytestmark = pytest.mark.unrecorded_searches("GenesByEdaSubset", "GenesByTextSearch")

_INVENTED = '{"studyId":"DS_e973eadd57","displayName":"x"}'


def _export(spec: str) -> StrategyStepNode:
    return StrategyStepNode(
        id="eda",
        search_name="GenesByEdaSubset",
        parameters={
            "eda_dataset_id": StringValue(value=DE_DATASET),
            "eda_analysis_spec": StringValue(value=spec),
        },
    )


def _written() -> str:
    request = eda_step_request(
        de_analysis(filters=[sample_filter()]), dataset_id=DE_DATASET
    )
    return request.eda_analysis_spec


def _beside(export: StrategyStepNode) -> StrategyStepNode:
    return StrategyStepNode(
        id="j1",
        search_name="__combine__",
        operator=CombineOp.INTERSECT,
        primary_input=StrategyStepNode(
            id="text",
            search_name="GenesByTextSearch",
            parameters={"text_expression": StringValue(value="kinase")},
        ),
        secondary_input=export,
    )


async def test_a_document_no_export_wrote_is_refused_before_any_write(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    env = Env(monkeypatch)

    with pytest.raises(AnalysisDocumentError) as refused:
        await build_the_tree(deps=new_thread(), root=_export(_INVENTED))

    assert (refused.value.placed.searches, refused.value.kept.searches) == (
        ("GenesByEdaSubset",),
        (),
    )
    assert env.wdk.writes == []


async def test_a_document_the_export_wrote_is_written(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    env = Env(monkeypatch)
    export = _export(_written())
    deps = replace(new_thread(), vouched_documents=analysis_documents([export]))

    outcome = await build_the_tree(deps=deps, root=export)

    assert outcome.failed_steps == []
    assert [w.method for w in env.wdk.writes][:1] == ["POST"]


async def test_a_rebuild_that_restates_a_held_export_keeps_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    Env(monkeypatch)
    export = _export(_written())
    deps = new_thread()
    await build_the_tree(
        deps=replace(deps, vouched_documents=analysis_documents([export])),
        root=export,
    )

    outcome = await build_the_tree(deps=deps, root=_beside(export))

    assert outcome.failed_steps == []


def _relaid(spec: str) -> str:
    return json.dumps(json.loads(spec), indent=2, sort_keys=True)


async def _holding_an_export(
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[Env, StrategyMutationContext, StrategyStepNode]:
    env = Env(monkeypatch)
    export = _export(_written())
    deps = new_thread()
    await build_the_tree(
        deps=replace(deps, vouched_documents=analysis_documents([export])),
        root=export,
    )
    return env, deps, export


async def test_a_held_export_restated_in_another_layout_is_written(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _env, deps, _export_step = await _holding_an_export(monkeypatch)
    relaid = _relaid(_written())

    outcome = await build_the_tree(deps=deps, root=_beside(_export(relaid)))

    assert (relaid != _written(), outcome.failed_steps) == (True, [])


async def test_another_document_on_a_held_export_is_kept_in_place(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _env, deps, _export_step = await _holding_an_export(monkeypatch)

    with pytest.raises(AnalysisDocumentError) as refused:
        await build_the_tree(deps=deps, root=_beside(_export(_INVENTED)))

    assert (refused.value.placed.searches, refused.value.kept.searches) == (
        (),
        ("GenesByEdaSubset",),
    )


async def test_a_refused_build_persists_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    Env(monkeypatch)
    persisted: list[StrategyGraph] = []

    async def _persist(**kwargs: Any) -> None:
        persisted.append(kwargs["graph"])

    monkeypatch.setattr(tree_build, "persist_strategy_ast_to_conversation", _persist)
    deps = new_thread()

    with pytest.raises(AnalysisDocumentError):
        await build_the_tree(deps=deps, root=_export(_INVENTED))

    graph = deps.strategy_session.get_graph(None)
    assert (persisted, graph is not None and graph.steps) == ([], {})
