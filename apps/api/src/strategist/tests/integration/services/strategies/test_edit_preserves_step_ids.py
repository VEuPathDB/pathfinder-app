"""An edit changes the step it names on the site and leaves the rest alone."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator
from typing import Any
from uuid import UUID, uuid4

import pytest
from assistant_core.persistence.models import Conversation
from pydantic import TypeAdapter
from pydantic_ai.exceptions import ModelRetry
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from veupathdb.domain.parameters import MultiPickValue, StringValue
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

from strategist.ai.graph.runtime import AgentDeps
from strategist.ai.graph.turn_records import TurnMarkers
from strategist.ai.tools.standalone._validation_helpers import (
    OperationPayload,
    StepOkResponse,
)
from strategist.ai.tools.standalone.strategy import apply_operations
from strategist.ai.tools.standalone.strategy_edits import update_leaf_params
from strategist.domain.strategy.revision import strategy_revision
from strategist.domain.strategy.session import StrategyGraph, StrategySession
from strategist.persistence.models import ConversationStrategy, User
from strategist.platform.identity import STRATEGIST_ASSISTANT_ID
from strategist.services.strategies import canonical_ops
from strategist.services.strategies.sync_state import WDKSyncState
from strategist.tests._support import wdk_write_stubs
from strategist.tests._support.record_classes import recorded_searches
from strategist.tests._support.recorded_searches import serve_stated_reads
from strategist.tests._support.recording_wdk import (
    RecordingWDK,
    held_by_the_site,
    served,
)
from strategist.tests._support.run_context import run_context_for
from strategist.tests._support.tool_returns import returned

# A strategy write defers the gene-set refresh onto the job queue.
pytestmark = pytest.mark.usefixtures("open_job_queue")

_PF = "Plasmodium falciparum 3D7"
WDK_IDS = {"step_tm": 100, "step_sp": 200, "step_join": 300}


class _RecordingAPI(RecordingWDK):
    def __init__(self) -> None:
        super().__init__()
        self.wdk.sizes = {100: 2122, 200: 45, 300: 7}


@pytest.fixture
def stub_api(monkeypatch: pytest.MonkeyPatch) -> _RecordingAPI:
    api = _RecordingAPI()
    monkeypatch.setitem(served, "site", api)
    wdk_write_stubs.serve_the_site(monkeypatch, api)
    serve_stated_reads(monkeypatch, list(recorded_searches().values()))
    monkeypatch.setattr(
        canonical_ops, "validate_parameters", wdk_write_stubs.keeps_every_value
    )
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
            id="step_tm",
            search_name="GenesByTransmembraneDomains",
            display_name="TM-domain genes",
            parameters={
                "organism": MultiPickValue(values=[_PF]),
                "min_tm": StringValue(value="2"),
            },
        ),
        secondary_input=StrategyStepNode(
            id="step_sp",
            search_name="GenesWithSignalPeptide",
            display_name="Signal-peptide genes",
            parameters={"organism": MultiPickValue(values=[_PF])},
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


def _deps(conv_id: UUID, session_maker: Any, user_id: UUID) -> AgentDeps:
    session = StrategySession(site_id="plasmodb")
    session.graph = _graph(conv_id)
    session.sync_state = WDKSyncState(
        wdk_step_ids=dict(WDK_IDS),
        wdk_strategy_id=555,
        step_counts={},
        wdk_step_tree=build_wdk_step_tree(_root(), WDK_IDS),
    )
    held_by_the_site(session)
    return AgentDeps(
        site_id="plasmodb",
        user_id=user_id,
        conversation_id=conv_id,
        db_session_factory=session_maker,
        cancel_event=asyncio.Event(),
        strategy_session=session,
        turn_markers=TurnMarkers(),
    )


async def _three_domains(deps: AgentDeps) -> StepOkResponse:
    edited = await update_leaf_params(
        run_context_for(deps, "call_edit"), "step_tm", {"min_tm": "3"}
    )
    return returned(edited, StepOkResponse)


async def test_edit_preserves_step_ids(
    db_session: AsyncSession,
    session_maker: async_sessionmaker[AsyncSession],
    seed_user: User,
    stub_api: _RecordingAPI,
) -> None:
    conv_id = await _seed(db_session, seed_user)
    deps = _deps(conv_id, session_maker, seed_user.id)

    assert (await _three_domains(deps)).step.id == "step_tm"

    patches = stub_api.named("update_step_search_config")
    assert [c.kwargs["step_id"] for c in patches] == [100]
    assert stub_api.named("create_step") == []
    assert stub_api.named("create_combined_step") == []
    assert stub_api.named("delete_step") == []
    sync_state = deps.strategy_session.sync_state
    assert sync_state is not None
    assert sync_state.wdk_step_ids == WDK_IDS


async def test_the_untouched_step_keeps_its_values(
    db_session: AsyncSession,
    session_maker: async_sessionmaker[AsyncSession],
    seed_user: User,
    stub_api: _RecordingAPI,
) -> None:
    del stub_api
    conv_id = await _seed(db_session, seed_user)
    deps = _deps(conv_id, session_maker, seed_user.id)

    await _three_domains(deps)

    graph = deps.strategy_session.get_graph(None)
    assert graph is not None
    untouched = _root().secondary_input
    assert untouched is not None
    assert graph.steps["step_sp"].parameters == untouched.parameters
    assert graph.steps["step_tm"].parameters["min_tm"] == StringValue(value="3")


async def test_edit_does_not_re_put_the_step_tree_when_topology_is_unchanged(
    db_session: AsyncSession,
    session_maker: async_sessionmaker[AsyncSession],
    seed_user: User,
    stub_api: _RecordingAPI,
) -> None:
    conv_id = await _seed(db_session, seed_user)

    await _three_domains(_deps(conv_id, session_maker, seed_user.id))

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
) -> None:
    conv_id = await _seed(db_session, seed_user)
    deps = _deps(conv_id, session_maker, seed_user.id)
    stale = strategy_revision(_graph(conv_id).to_strategy_ast())
    graph = deps.strategy_session.get_graph(None)
    assert graph is not None
    graph.steps["step_sp"].parameters["organism"] = MultiPickValue(
        values=["Plasmodium knowlesi strain H"]
    )

    with pytest.raises(ModelRetry) as excinfo:
        await apply_operations(
            run_context_for(deps, "call_edit"),
            stale,
            [
                TypeAdapter(OperationPayload).validate_python(
                    {
                        "kind": "updateStepParams",
                        "stepId": "step_tm",
                        "parameters": {"min_tm": "3"},
                    }
                )
            ],
        )

    assert "the strategy changed since you last read it" in str(excinfo.value)
    assert stub_api.named("update_step_search_config") == []
