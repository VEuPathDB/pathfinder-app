from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from assistant_core.capabilities.refused_calls import CallRefused
from pydantic_ai import ApprovalRequired
from veupathdb.domain.strategy import CombineOp, StrategyAst, flatten_tree
from veupathdb.wdk import WDKSearch

from strategist.ai.lead.sub_agent_tools import LeadDeps
from strategist.ai.single import restores, tools
from strategist.domain.strategy.operational_spec import OperationalSpec
from strategist.domain.strategy.revision import strategy_revision
from strategist.persistence.models import StrategyRevisionView
from strategist.services.strategies import insert_saved, revision_ops
from strategist.services.strategies.insert_saved import ClonedSavedStrategy
from strategist.tests._support.database import detached_session
from strategist.tests._support.record_classes import recorded_searches
from strategist.tests._support.recorded_searches import serve_stated_reads
from strategist.tests._support.run_context import lead_run_context, turn_runtime
from strategist.tests.unit.ai._single_turns import (
    REPLACE_QUESTION,
    Asked,
    approved,
    asked,
    empty_strategy,
    held_strategy,
    single_context,
    stub_api,
)
from strategist.tests.unit.ai.tools._spec_contradiction_case import (
    MIC2,
    PERCENTILE,
    measured_deps,
)
from strategist.tests.unit.ai.tools._strategy_edit_stubs import (
    StubAPI,
    combine,
    leaf,
    stated_leaf,
)

pytestmark = pytest.mark.unrecorded_searches("GroupsByPhyleticPattern")

__all__ = ["asked", "stub_api"]

_PHYLETIC_SEARCH = "GroupsByPhyleticPattern"
_EXPRESSION = "FERN>=2T"
_PHYLETIC = WDKSearch.model_validate(
    {
        "urlSegment": _PHYLETIC_SEARCH,
        "fullName": f"GroupQuestions.{_PHYLETIC_SEARCH}",
        "displayName": "Phyletic pattern",
        "parameters": [
            {
                "name": "phyletic_expression",
                "type": "string",
                "displayName": "Expression",
                "isVisible": True,
                "isReadOnly": False,
                "allowEmptyValue": False,
                "dependentParams": [],
                "length": 4000,
            }
        ],
    }
)


async def test_a_build_over_a_strategy_asks_first_naming_its_steps_and_genes(
    asked: Asked,
) -> None:
    session = held_strategy()
    with pytest.raises(ApprovalRequired):
        await tools.build_strategy(single_context(session), stated_leaf("n"))

    graph = session.graph
    assert graph is not None
    assert (asked.summaries(), sorted(graph.steps)) == (
        [REPLACE_QUESTION],
        ["a", "b", "c"],
    )


async def test_an_approved_build_replaces_the_strategy_it_asked_about(
    asked: Asked, stub_api: StubAPI
) -> None:
    session = held_strategy()
    ctx = single_context(session)
    with pytest.raises(ApprovalRequired):
        await tools.build_strategy(ctx, stated_leaf("n"))

    await tools.build_strategy(approved(ctx), stated_leaf("n"))

    graph = session.graph
    assert graph is not None
    assert (sorted(graph.steps), stub_api.created_searches(), asked.summaries()) == (
        ["n"],
        ["GenesByTaxon"],
        [REPLACE_QUESTION],
    )


async def test_a_yes_to_a_strategy_that_moved_since_the_question_asks_again(
    asked: Asked, stub_api: StubAPI
) -> None:
    session = held_strategy()
    ctx = single_context(session)
    with pytest.raises(ApprovalRequired):
        await tools.build_strategy(ctx, stated_leaf("n"))
    graph = session.graph
    assert graph is not None
    graph.steps["c"].operator = CombineOp.UNION

    with pytest.raises(ApprovalRequired):
        await tools.build_strategy(approved(ctx), stated_leaf("n"))

    assert (asked.summaries(), sorted(graph.steps), stub_api.created_searches()) == (
        [REPLACE_QUESTION, REPLACE_QUESTION],
        ["a", "b", "c"],
        [],
    )


async def test_a_first_build_runs_without_asking(
    asked: Asked, stub_api: StubAPI
) -> None:
    session = empty_strategy()

    await tools.build_strategy(single_context(session), stated_leaf("n"))

    graph = session.graph
    assert graph is not None
    assert (sorted(graph.steps), asked.summaries(), stub_api.created_searches()) == (
        ["n"],
        [],
        ["GenesByTaxon"],
    )


async def test_the_phyletic_text_is_written_as_the_step_s_value(
    stub_api: StubAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    serve_stated_reads(monkeypatch, [*recorded_searches().values(), _PHYLETIC])
    session = empty_strategy()
    root = stated_leaf("n").model_copy(
        update={
            "search_name": _PHYLETIC_SEARCH,
            "parameters": {"phyletic_expression": _EXPRESSION},
        }
    )

    await tools.build_strategy(single_context(session), root)

    [call] = stub_api.named("create_step")
    assert (call.kwargs["search_name"], call.kwargs["parameters"]) == (
        _PHYLETIC_SEARCH,
        {"phyletic_expression": _EXPRESSION},
    )


async def test_a_replace_at_the_root_asks_first(asked: Asked) -> None:
    with pytest.raises(ApprovalRequired):
        await tools.replace_subtree(
            single_context(held_strategy()), "c", stated_leaf("n")
        )

    assert asked.summaries() == [REPLACE_QUESTION]


async def test_a_replace_of_one_step_runs_at_once(
    asked: Asked, stub_api: StubAPI
) -> None:
    session = held_strategy()
    await tools.replace_subtree(single_context(session), "a", stated_leaf("n"))

    graph = session.graph
    assert graph is not None
    assert (sorted(graph.steps), asked.summaries()) == (["b", "c", "n"], [])
    assert 100 in stub_api.step_ids("delete_step")


async def test_a_delete_of_one_step_runs_at_once(
    asked: Asked, stub_api: StubAPI
) -> None:
    session = held_strategy()
    await tools.delete_step(single_context(session), "a")

    graph = session.graph
    assert graph is not None
    assert (sorted(graph.steps), asked.summaries()) == (["b"], [])
    assert stub_api.step_ids("delete_step") == {100, 300}


async def test_a_value_change_is_written(stub_api: StubAPI) -> None:
    deps = measured_deps()

    await tools.update_leaf_params(
        single_context(deps.strategy_session), MIC2, {PERCENTILE: 80}
    )

    assert stub_api.search_configs() == [(104, {PERCENTILE: "80"})]


def test_a_single_thread_holds_no_spec() -> None:
    state = lead_run_context().deps.state
    state.domain.operational_spec = OperationalSpec(goal="find kinases")

    with pytest.raises(ValueError, match="holds no operational spec"):
        LeadDeps(
            state=state,
            intent=None,
            runtime=turn_runtime(build_agent="single"),
            retrieved_memories=[],
        )


_SAVED_ID = 4410


def _serve_saved(monkeypatch: pytest.MonkeyPatch) -> None:
    async def _clone(site_id: str, saved_wdk_strategy_id: int) -> ClonedSavedStrategy:
        del site_id
        return ClonedSavedStrategy(
            root=combine("s", leaf("p"), leaf("q")),
            name="Secreted kinases",
            record_type="transcript",
            wdk_strategy_id=saved_wdk_strategy_id,
        )

    async def _nothing(**_kwargs: object) -> None:
        return None

    monkeypatch.setattr(restores, "clone_saved_strategy", _clone)
    monkeypatch.setattr(insert_saved, "clone_saved_strategy", _clone)
    monkeypatch.setattr(insert_saved, "_record_consumer", _nothing)


async def test_a_saved_strategy_over_a_strategy_asks_first(
    asked: Asked, monkeypatch: pytest.MonkeyPatch
) -> None:
    _serve_saved(monkeypatch)
    session = held_strategy()

    with pytest.raises(ApprovalRequired):
        await restores.insert_saved_strategy(single_context(session), _SAVED_ID)

    graph = session.graph
    assert graph is not None
    assert (asked.summaries(), sorted(graph.steps)) == (
        [REPLACE_QUESTION],
        ["a", "b", "c"],
    )


async def test_an_approved_saved_strategy_becomes_the_strategy(
    asked: Asked, stub_api: StubAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    _serve_saved(monkeypatch)
    session = held_strategy()
    ctx = single_context(session)
    with pytest.raises(ApprovalRequired):
        await restores.insert_saved_strategy(ctx, _SAVED_ID)

    await restores.insert_saved_strategy(approved(ctx), _SAVED_ID)

    graph = session.graph
    assert graph is not None
    assert (sorted(graph.steps), len(stub_api.combines()), asked.summaries()) == (
        ["p", "q", "s"],
        1,
        [REPLACE_QUESTION],
    )


async def test_a_saved_strategy_joined_to_a_step_runs_at_once(
    asked: Asked, stub_api: StubAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    del stub_api
    _serve_saved(monkeypatch)
    session = held_strategy()

    await restores.insert_saved_strategy(
        single_context(session), _SAVED_ID, target_step_id="a"
    )

    graph = session.graph
    assert graph is not None
    joined = [s for s in graph.steps.values() if s.expanded_strategy_id == _SAVED_ID]
    assert ([s.primary_input_id for s in joined], asked.summaries()) == (["a"], [])


def _revision_view(ast: StrategyAst) -> StrategyRevisionView:
    return StrategyRevisionView(
        id=1,
        conversation_id=uuid4(),
        revision=strategy_revision(ast),
        record_type=ast.record_type,
        strategy_ast=ast.model_dump(by_alias=True, mode="json", exclude_none=True),
        step_count=len(flatten_tree(ast.root)),
        created_at=datetime.now(UTC),
    )


def _serve_previous(
    monkeypatch: pytest.MonkeyPatch, held: StrategyRevisionView | None
) -> None:
    async def _previous(
        *_args: object, **_kwargs: object
    ) -> StrategyRevisionView | None:
        return held

    monkeypatch.setattr(revision_ops, "previous_revision", _previous)


async def test_an_undo_after_a_delete_restores_the_strategy_before_it(
    stub_api: StubAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    del stub_api
    session = held_strategy()
    graph = session.graph
    assert graph is not None
    before = graph.to_strategy_ast()
    assert before is not None
    ctx = single_context(session, db_session_factory=detached_session)
    await tools.delete_step(ctx, "a")
    _serve_previous(monkeypatch, _revision_view(before))

    await restores.undo_last_change(ctx)

    restored = session.graph
    assert restored is not None
    assert strategy_revision(restored.to_strategy_ast()) == strategy_revision(before)


async def test_an_undo_with_no_earlier_strategy_names_no_tool_it_lacks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _serve_previous(monkeypatch, None)
    ctx = single_context(held_strategy(), db_session_factory=detached_session)

    with pytest.raises(CallRefused) as refused:
        await restores.undo_last_change(ctx)

    assert str(refused.value) == (
        "Nothing to undo: the conversation holds no strategy before the last change."
    )
