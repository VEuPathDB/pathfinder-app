"""A recovery pass marks the turn only when it wrote to the strategy."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any
from uuid import uuid4

import pytest
from pydantic_ai import RunContext, Tool
from pydantic_ai.toolsets.function import FunctionToolset
from veupathdb_mcp.catalog import ParameterInfo

from strategist.ai.graph.runtime import AgentDeps
from strategist.ai.lead import answered_strategy, sub_agent_dispatch, sub_agent_tools
from strategist.ai.lead.deltas import RecoveryDelta
from strategist.ai.lead.sub_agent_dispatch import run_recovery
from strategist.ai.lead.sub_agent_tools import LeadDeps
from strategist.domain.strategy.build_outcome import BuildOutcome, built_counts
from strategist.domain.strategy.operational_spec import (
    Criterion,
    OperationalSpec,
    SpecStructure,
    StructureNode,
)
from strategist.domain.strategy.session import StrategySession
from strategist.services.strategies.commit_tree import CommittedTree
from strategist.services.strategies.sync import SyncResult
from strategist.services.strategies.sync_state import ensure_sync_state
from strategist.tests._support.scripted import scripted_with
from strategist.tests._support.sub_agents import pinned_sub_agent
from strategist.tests._support.wdk_write_stubs import no_stored_thread
from strategist.tests.unit.ai.lead.conftest import (
    call_then_final_model,
    final_result_model,
    lead_deps,
    pipeline_state,
    session_with_one_step,
)

_REASON = "fix the step that pushed nothing"
_RECOVERY_FINAL: dict[str, Any] = {
    "actionsTaken": ["re-read the step"],
    "followUpNeeded": False,
}
_ROOT_COUNT = 214
_INSTRUCTIONS = "Follow the script."


def _deps(session: StrategySession) -> LeadDeps:
    state = pipeline_state(user_prompt="Recover it.", user_message_id=uuid4())
    state.domain.last_build_outcome = BuildOutcome(
        pushed_step_ids=["step_a"],
    )
    return lead_deps(state, strategy_session=session)


def _sync_result() -> SyncResult:
    return SyncResult(
        wdk_strategy_id=901,
        wdk_url="https://qa.plasmodb.org/plasmo.qa/app/workspace/strategies/901",
        root_step_id=5001,
        counts={"step_a": _ROOT_COUNT},
        root_count=_ROOT_COUNT,
        zero_step_ids=[],
        step_count=1,
    )


def _committed() -> CommittedTree:
    return CommittedTree(
        pushed=[],
        failures=[],
        drafts=[],
        skipped=[],
        sync=_sync_result(),
        record_type="transcript",
        held={},
        put=True,
    )


@pytest.fixture
def quiet_sync(monkeypatch: pytest.MonkeyPatch) -> None:
    """The re-sync reads counts into the sync state and puts no step on VEuPathDB."""

    async def _sync(**kwargs: Any) -> CommittedTree:
        committed = _committed()
        kwargs["sync_state"].wdk_strategy_id = 901
        kwargs["sync_state"].step_counts = {"step_a": _ROOT_COUNT}
        return committed

    async def _sheets(**kwargs: Any) -> dict[str, list[ParameterInfo]]:
        return {name: [] for name in kwargs["search_names"]}

    monkeypatch.setattr(sub_agent_dispatch, "commit_tree", _sync)
    monkeypatch.setattr(answered_strategy, "sheet_params_for_searches", _sheets)
    no_stored_thread(monkeypatch)


def _renaming_toolset() -> FunctionToolset[AgentDeps]:
    """One tool that changes the search the step runs."""

    async def rename_the_search(ctx: RunContext[AgentDeps], search_name: str) -> str:
        graph = ctx.deps.strategy_session.get_graph(None)
        assert graph is not None
        graph.steps["step_a"].search_name = search_name
        return f"step_a now runs {search_name}"

    return FunctionToolset[AgentDeps](tools=[Tool(rename_the_search)])


@pytest.fixture
def renaming_sub_agent(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(
        sub_agent_tools,
        "scripted",
        scripted_with(
            model=lambda: call_then_final_model(
                "rename_the_search",
                {"search_name": "GenesByTaxon"},
                _RECOVERY_FINAL,
            )
        ),
    )
    with pinned_sub_agent(
        monkeypatch,
        "execution",
        toolsets=[_renaming_toolset()],
        instructions=_INSTRUCTIONS,
    ):
        yield


@pytest.fixture
def idle_sub_agent(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """A recovery pass that answers and calls no tool."""
    monkeypatch.setattr(
        sub_agent_tools,
        "scripted",
        scripted_with(model=lambda: final_result_model(_RECOVERY_FINAL)),
    )
    with pinned_sub_agent(
        monkeypatch,
        "execution",
        toolsets=[_renaming_toolset()],
        instructions=_INSTRUCTIONS,
    ):
        yield


async def _recover(deps: LeadDeps) -> RecoveryDelta | object:
    return await run_recovery(
        deps=deps,
        parent_tool_call_id="lead_call_recover",
        reason=_REASON,
    )


@pytest.mark.foreign_tool_names(
    "a stub execution toolset receives the production work order"
)
@pytest.mark.usefixtures("collector", "idle_sub_agent", "quiet_sync")
async def test_a_recovery_that_wrote_nothing_leaves_the_turn_unchanged() -> None:
    session = session_with_one_step()
    deps = _deps(session)

    result = await _recover(deps)

    assert isinstance(result, RecoveryDelta)
    assert deps.state.turn_markers.built is False
    assert deps.state.turn_markers.changed_strategy is False


@pytest.mark.foreign_tool_names(
    "a stub execution toolset receives the production work order"
)
@pytest.mark.usefixtures("collector", "idle_sub_agent", "quiet_sync")
async def test_a_recovery_that_wrote_nothing_still_takes_the_fresh_counts() -> None:
    """The re-sync read the strategy, so the ledger reports what it read."""
    deps = _deps(session_with_one_step())

    await _recover(deps)

    outcome = deps.state.domain.last_build_outcome
    session = deps.runtime.strategy_session
    assert outcome is not None
    assert built_counts(session.graph, session.sync_state).root_count == _ROOT_COUNT
    assert outcome.wdk_strategy_id == 901


@pytest.mark.foreign_tool_names(
    "a stub execution toolset receives the production work order"
)
@pytest.mark.usefixtures("collector", "renaming_sub_agent", "quiet_sync")
async def test_a_recovery_writes_what_it_changed_onto_the_spec() -> None:
    """Recovery edits the steps, so the spec takes its writes rather than
    reading them as the researcher's own edit on the next turn."""
    session = session_with_one_step()
    deps = _deps(session)
    spec = OperationalSpec(
        goal="recover it",
        criteria=[Criterion(id="step_a", text="kinases", search_name="GenesByText")],
        structure=SpecStructure(root=StructureNode(kind="leaf", criterion_id="step_a")),
    )
    deps.state.domain.operational_spec = spec
    deps.state.domain.answered_spec = spec.model_copy(deep=True)
    graph = session.get_graph(None)
    assert graph is not None
    deps.state.domain.answered_graph = graph.to_strategy_ast()

    await _recover(deps)

    domain = deps.state.domain
    assert domain.answered_graph == graph.to_strategy_ast()
    assert domain.answered_spec is not None
    assert domain.answered_spec.criteria[0].search_name == "GenesByTaxon"
    assert domain.operational_spec is not None
    assert domain.operational_spec.criteria[0].search_name == "GenesByTaxon"


@pytest.mark.foreign_tool_names(
    "a stub execution toolset receives the production work order"
)
@pytest.mark.usefixtures("collector", "renaming_sub_agent", "quiet_sync")
async def test_a_recovery_that_changed_a_step_marks_the_turn() -> None:
    session = session_with_one_step()
    deps = _deps(session)

    result = await _recover(deps)

    assert isinstance(result, RecoveryDelta)
    graph = session.get_graph(None)
    assert graph is not None
    assert graph.steps["step_a"].search_name == "GenesByTaxon"
    assert deps.state.turn_markers.built is True
    assert deps.state.turn_markers.changed_strategy is True


@pytest.mark.foreign_tool_names(
    "a stub execution toolset receives the production work order"
)
@pytest.mark.usefixtures("collector", "idle_sub_agent")
async def test_a_recovery_whose_resync_pushed_a_step_marks_the_turn(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The plan is untouched, and the step it names now stands on VEuPathDB."""
    session = session_with_one_step()

    async def _sync(**kwargs: object) -> CommittedTree:
        del kwargs
        ensure_sync_state(session).wdk_step_ids["step_a"] = 5001
        return _committed()

    async def _sheets(**kwargs: Any) -> dict[str, list[ParameterInfo]]:
        return {name: [] for name in kwargs["search_names"]}

    monkeypatch.setattr(sub_agent_dispatch, "commit_tree", _sync)
    monkeypatch.setattr(answered_strategy, "sheet_params_for_searches", _sheets)
    no_stored_thread(monkeypatch)
    deps = _deps(session)

    await _recover(deps)

    assert deps.state.turn_markers.changed_strategy is True
