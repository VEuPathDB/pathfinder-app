"""An edit turn changes the steps it names and leaves the rest alone.

The filed run rebuilt every step, so four WDK step ids changed and a hand
edit was reverted. The edit dispatch pushes operations instead.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator
from typing import Any
from uuid import UUID, uuid4

import pytest
from assistant_core.persistence.models import Conversation
from pydantic_ai.exceptions import ModelRetry
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from veupathdb.domain.parameters import MultiPickValue, NumberValue
from veupathdb.domain.strategy import (
    COMBINE_SEARCH_NAME,
    CombineOp,
    StrategyAst,
    StrategyStepNode,
    flatten_tree,
)
from veupathdb.wdk import (
    build_wdk_step_tree,
)

from strategist.ai.graph.runtime import AgentDeps, Context
from strategist.ai.graph.state import PipelineState, StrategyDomainState
from strategist.ai.lead import edit_dispatch, frame_dispatch
from strategist.ai.lead.deltas import EditDelta, FrameResult
from strategist.ai.lead.edit_dispatch import run_edit
from strategist.ai.lead.sub_agent_tools import LeadDeps
from strategist.domain.strategy.operational_spec import OperationalSpec
from strategist.domain.strategy.session import StrategyGraph, StrategySession
from strategist.domain.strategy.spec_hydration import spec_from_ast
from strategist.persistence.models import ConversationStrategy, User
from strategist.platform.identity import STRATEGIST_ASSISTANT_ID
from strategist.services.strategies import commit_tree, live_counts
from strategist.services.strategies.sync_state import WDKSyncState
from strategist.tests._support import wdk_write_stubs
from strategist.tests._support.bound_values import stated
from strategist.tests._support.recording_wdk import (
    RecordingWDK,
    held_by_the_site,
    served,
)

# A strategy write defers the gene-set refresh onto the job queue.
pytestmark = [
    pytest.mark.usefixtures("open_job_queue"),
    pytest.mark.unrecorded_searches("GenesByGoTerm"),
]

WDK_IDS = {"step_text": 100, "step_go": 200, "step_join": 300}


class _RecordingAPI(RecordingWDK):
    def __init__(self) -> None:
        super().__init__()
        self.wdk.sizes = {100: 2122, 200: 45, 300: 7}


@pytest.fixture
def stub_api(monkeypatch: pytest.MonkeyPatch) -> _RecordingAPI:
    api = _RecordingAPI()
    monkeypatch.setitem(served, "site", api)
    for module in (commit_tree, live_counts):
        monkeypatch.setattr(module, "get_strategy_api", lambda _site_id: api)

    wdk_write_stubs.stub_every_catalog_read(monkeypatch)
    monkeypatch.setattr(edit_dispatch, "get_stream_writer", lambda: lambda _chunk: None)
    return api


@pytest.fixture
async def db_session(
    session_maker: async_sessionmaker[AsyncSession],
    db_cleaner: None,
) -> AsyncGenerator[AsyncSession]:
    del db_cleaner
    async with session_maker() as session:
        yield session


@pytest.fixture
async def seed_user(db_session: AsyncSession) -> User:
    user = User(id=uuid4())
    db_session.add(user)
    await db_session.flush()
    await db_session.commit()
    return user


def _root() -> StrategyStepNode:
    return StrategyStepNode(
        id="step_join",
        search_name=COMBINE_SEARCH_NAME,
        operator=CombineOp.INTERSECT,
        primary_input=StrategyStepNode(
            id="step_text",
            search_name="GenesByText",
            display_name="protease text",
            parameters={
                "text_expression": MultiPickValue(values=["protease"]),
                "organism": MultiPickValue(values=["Plasmodium"]),
            },
        ),
        secondary_input=StrategyStepNode(
            id="step_go",
            search_name="GenesByGoTerm",
            display_name="proteolysis GO",
            parameters={
                "organism": MultiPickValue(values=["Plasmodium"]),
                "min_evidence": NumberValue(value=2),
            },
        ),
    )


async def _seed(db_session: AsyncSession, user: User) -> UUID:
    ast = StrategyAst(
        record_type="transcript", root=_root(), wdk_step_ids=dict(WDK_IDS)
    )
    conv = Conversation(
        assistant_id=STRATEGIST_ASSISTANT_ID,
        id=uuid4(),
        user_id=user.id,
        site_id="plasmodb",
        name="Test strategy",
    )
    db_session.add(conv)
    await db_session.flush()
    db_session.add(
        ConversationStrategy(
            conversation_id=conv.id,
            wdk_strategy_id=555,
            strategy_ast=ast.model_dump(by_alias=True, exclude_none=True, mode="json"),
        )
    )
    await db_session.commit()
    return conv.id


def _graph(conv_id: UUID) -> StrategyGraph:
    graph = StrategyGraph(
        graph_id=str(conv_id), name="Test strategy", site_id="plasmodb"
    )
    graph.record_type = "transcript"
    graph.steps = flatten_tree(_root())
    graph.recompute_roots()
    graph.last_step_id = "step_join"
    return graph


def _before() -> OperationalSpec:
    return spec_from_ast(
        StrategyAst(record_type="transcript", root=_root()),
        goal="proteases in Plasmodium",
        listed={},
    )


def _deps(conv_id: UUID, session_maker: Any) -> LeadDeps:
    session = StrategySession(site_id="plasmodb")
    session.graph = _graph(conv_id)
    session.sync_state = WDKSyncState(
        wdk_step_ids=dict(WDK_IDS),
        wdk_strategy_id=555,
        step_counts={},
        wdk_step_tree=build_wdk_step_tree(_root(), WDK_IDS),
    )
    held_by_the_site(session)
    before = _before()
    state = PipelineState(
        conversation_id=conv_id,
        user_id=uuid4(),
        site_id="plasmodb",
        mode="strategy",
        user_prompt="use P. vivax for the GO criterion, keep the rest",
        domain=StrategyDomainState(
            operational_spec=before.model_copy(deep=True),
            spec_before_turn=before.model_copy(deep=True),
        ),
    )
    runtime = Context(
        site_id="plasmodb",
        user_id=state.user_id,
        strategy_session=session,
        db_session_factory=session_maker,
        cancel_event=asyncio.Event(),
    )
    return LeadDeps(state=state, intent=None, runtime=runtime, retrieved_memories=[])


def _organism_swap(before: OperationalSpec) -> OperationalSpec:
    after = before.model_copy(deep=True)
    for criterion in after.criteria:
        if criterion.id == "step_go":
            criterion.resolved_params["organism"] = stated(
                MultiPickValue(values=["Plasmodium vivax P01"])
            )
    return after


def _stub_frame(monkeypatch: pytest.MonkeyPatch, after: OperationalSpec) -> None:
    async def _fake(**kwargs: Any) -> FrameResult:
        agent_deps: AgentDeps = kwargs["agent_deps"]
        agent_deps.agent_state.operational_spec_draft = after.model_copy(deep=True)
        return FrameResult(disposition="spec_ready")

    monkeypatch.setattr(frame_dispatch, "stream_sub_agent", _fake)


async def test_edit_preserves_step_ids(
    db_session: AsyncSession,
    session_maker: async_sessionmaker[AsyncSession],
    seed_user: User,
    stub_api: _RecordingAPI,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    conv_id = await _seed(db_session, seed_user)
    deps = _deps(conv_id, session_maker)
    _stub_frame(monkeypatch, _organism_swap(_before()))

    result = await run_edit(deps=deps, parent_tool_call_id="t1", reason="swap organism")

    assert isinstance(result, EditDelta)
    patches = stub_api.named("update_step_search_config")
    assert [c.kwargs["step_id"] for c in patches] == [200]
    assert stub_api.named("create_step") == []
    assert stub_api.named("create_combined_step") == []
    assert stub_api.named("delete_step") == []
    sync_state = deps.runtime.strategy_session.sync_state
    assert sync_state is not None
    assert sync_state.wdk_step_ids == WDK_IDS


async def test_the_untouched_criterion_keeps_its_values(
    db_session: AsyncSession,
    session_maker: async_sessionmaker[AsyncSession],
    seed_user: User,
    stub_api: _RecordingAPI,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    del stub_api
    conv_id = await _seed(db_session, seed_user)
    deps = _deps(conv_id, session_maker)
    _stub_frame(monkeypatch, _organism_swap(_before()))

    result = await run_edit(deps=deps, parent_tool_call_id="t1", reason="swap organism")

    assert isinstance(result, EditDelta)
    assert result.diff.render() == "kept 1, changed 1, added 0, dropped 0"
    assert result.preserved_step_ids == ["step_text"]
    graph = deps.runtime.strategy_session.get_graph(None)
    assert graph is not None
    untouched = _before().criteria[0]
    assert untouched.id == "step_text"
    assert graph.steps["step_text"].parameters == untouched.param_values


async def test_edit_does_not_re_put_the_step_tree_when_topology_is_unchanged(
    db_session: AsyncSession,
    session_maker: async_sessionmaker[AsyncSession],
    seed_user: User,
    stub_api: _RecordingAPI,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    conv_id = await _seed(db_session, seed_user)
    deps = _deps(conv_id, session_maker)
    _stub_frame(monkeypatch, _organism_swap(_before()))

    await run_edit(deps=deps, parent_tool_call_id="t1", reason="swap organism")

    trees = [
        c.kwargs["step_tree"]
        for c in [
            *stub_api.named("update_strategy"),
            *stub_api.named("create_strategy"),
        ]
        if c.kwargs["step_tree"] is not None
    ]
    assert trees == []
    assert stub_api.named("create_step") == []


async def test_edit_refuses_on_a_changed_revision(
    db_session: AsyncSession,
    session_maker: async_sessionmaker[AsyncSession],
    seed_user: User,
    stub_api: _RecordingAPI,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    conv_id = await _seed(db_session, seed_user)
    deps = _deps(conv_id, session_maker)
    after = _organism_swap(_before())

    async def _fake(**kwargs: Any) -> FrameResult:
        agent_deps: AgentDeps = kwargs["agent_deps"]
        agent_deps.agent_state.operational_spec_draft = after.model_copy(deep=True)
        # The researcher saves an editor change while the pass is running.
        graph = deps.runtime.strategy_session.get_graph(None)
        assert graph is not None
        graph.steps["step_text"].parameters["organism"] = MultiPickValue(
            values=["Plasmodium falciparum 3D7"]
        )
        return FrameResult(disposition="spec_ready")

    monkeypatch.setattr(frame_dispatch, "stream_sub_agent", _fake)

    with pytest.raises(ModelRetry) as excinfo:
        await run_edit(deps=deps, parent_tool_call_id="t1", reason="swap organism")

    assert "changed while this edit was being planned" in str(excinfo.value)
    assert stub_api.named("update_step_search_config") == []
    # The refusal puts back the spec the turn found, so a retry still sees the
    # criteria it has to preserve.
    spec = deps.state.domain.operational_spec
    assert spec is not None
    assert {c.id for c in spec.criteria} == {"step_text", "step_go"}
    assert spec.criteria[1].param_values["organism"] == MultiPickValue(
        values=["Plasmodium"]
    )
