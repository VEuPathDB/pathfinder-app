"""Strategist, assembled as one assistant, still declares every part it needs."""

from __future__ import annotations

import asyncio
from uuid import UUID, uuid4

import pytest
from assistant_core.conversation.stream_parts.registry import (
    StreamPartRegistry,
)
from assistant_core.persistence.models import Conversation
from assistant_core.spec import TurnContextRequest, TurnStart
from langgraph.checkpoint.memory import InMemorySaver
from pydantic_ai.models.function import FunctionModel
from pydantic_ai.toolsets.function import FunctionToolset

from strategist.ai.graph.runtime import Context
from strategist.ai.graph.state import PipelineState, StrategyDomainState
from strategist.assistants import strategist_spec
from strategist.assistants.registry import get_assistant_registry
from strategist.assistants.strategist_spec import build_strategist_spec
from strategist.domain.memory import MEMORY_KINDS
from strategist.persistence.models import ConversationStrategyView
from strategist.platform.identity import STRATEGIST_ASSISTANT_ID
from strategist.platform.tool_sources import RESEARCH_MCP_SOURCE_ID
from strategist.services.wdk_identity import require_registered_wdk_login
from strategist.tests._support.models import DEFAULT_MODEL


def test_the_registry_serves_strategist_by_default() -> None:
    registry = get_assistant_registry()

    assert registry.default_id == STRATEGIST_ASSISTANT_ID
    assert registry.resolve(STRATEGIST_ASSISTANT_ID).assistant_id == "strategist"


def test_its_graph_factory_builds_the_single_agent_graph() -> None:
    compiled = build_strategist_spec().build_graph(InMemorySaver())

    assert set(compiled.get_graph().nodes) >= {"single", "finalize_turn"}


def test_a_turn_ends_on_its_strategy_change() -> None:
    assert (
        build_strategist_spec().turn_epilogue is strategist_spec.strategy_change_chunks
    )


def test_its_initial_state_is_a_pipeline_state() -> None:
    start = TurnStart(
        conversation_id=uuid4(),
        user_id=uuid4(),
        site_id="plasmodb",
        mode="build",
        turn_message_id=uuid4(),
        turn_start_event_id=0,
        user_prompt="find kinases",
    )

    state = build_strategist_spec().build_initial_state(start)

    assert isinstance(state, PipelineState)
    assert state.user_prompt == "find kinases"
    assert state.domain == StrategyDomainState()


def _install_strategy(
    monkeypatch: pytest.MonkeyPatch,
    strategy: ConversationStrategyView,
) -> None:
    class _Session:
        async def __aenter__(self) -> _Session:
            return self

        async def __aexit__(self, *_exc: object) -> None:
            return None

    class _Repo:
        def __init__(self, _session: _Session) -> None:
            return None

        async def get_strategy(
            self, _conversation_id: UUID
        ) -> ConversationStrategyView:
            return strategy

    monkeypatch.setattr(strategist_spec, "async_session_factory", _Session)
    monkeypatch.setattr(strategist_spec, "ConversationRepository", _Repo)


async def test_its_turn_context_is_the_product_context(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _install_strategy(monkeypatch, ConversationStrategyView())
    sources = {"research": FunctionToolset[object]()}
    request = TurnContextRequest(
        conversation=Conversation(id=uuid4(), name="", site_id="plasmodb"),
        site_id="plasmodb",
        user_id=uuid4(),
        memory_store=None,
        cancel_event=asyncio.Event(),
        phase_models={"explore": DEFAULT_MODEL},
        phase_reasoning={},
        tool_sources=sources,
    )

    context = await build_strategist_spec().build_turn_context(request)

    assert isinstance(context, Context)
    assert context.site_id == "plasmodb"
    assert context.strategy_session is not None
    assert context.phase_models == {"explore": DEFAULT_MODEL}
    assert context.tool_sources == sources


async def test_a_turn_without_a_conversation_opens_an_empty_session(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _boom(_session: object) -> object:
        pytest.fail("ConversationRepository must not be called")

    monkeypatch.setattr(strategist_spec, "ConversationRepository", _boom)
    request = TurnContextRequest(
        conversation=None,
        site_id="toxodb",
        user_id=uuid4(),
        memory_store=None,
        cancel_event=asyncio.Event(),
        phase_models={},
        phase_reasoning={},
        tool_sources={},
    )

    context = await build_strategist_spec().build_turn_context(request)

    assert isinstance(context, Context)
    assert context.strategy_session is not None
    assert context.strategy_session.site_id == "toxodb"
    assert context.strategy_session.graph is None


def test_it_declares_the_research_source_by_the_id_this_deployment_admits() -> None:
    """The research tools are served, so the assistant asks for the server."""
    declared = build_strategist_spec().tool_sources

    assert len(declared) == 1
    source = declared[0]
    assert source.name == "research"
    assert source.source_id == RESEARCH_MCP_SOURCE_ID
    assert source.tools == frozenset({"web_search", "literature_search", "read_paper"})
    # Absent by default, so a deployment that admits no such server still runs.
    assert source.required is False


def test_it_registers_the_strategy_and_the_eda_stream_parts() -> None:
    registry = StreamPartRegistry()
    hook = build_strategist_spec().register_stream_parts
    assert hook is not None

    hook(registry)

    kinds = registry.kinds()
    assert "data-graph-snapshot" in kinds
    assert "data-strategy-change" in kinds
    assert {
        "data-eda.analysis-state",
        "data-eda.subset-preview",
        "data-eda.viz",
    } <= kinds


def test_its_mock_factory_returns_the_scripted_function_model() -> None:
    model = build_strategist_spec().build_mock_model()

    assert isinstance(model, FunctionModel)
    assert model.model_name == "mock:deterministic"


def test_it_declares_the_product_memory_kinds() -> None:
    assert build_strategist_spec().memory_kinds == frozenset(
        {"gene_set_note", "strategy", "preference", "knowledge", "case"},
    )


def test_it_declares_this_products_memory_kinds() -> None:
    """The runtime validates a kind's shape; which kinds exist is declared here."""
    assert build_strategist_spec().memory_kinds == set(MEMORY_KINDS)


def test_it_declares_the_registered_wdk_login_requirement() -> None:
    assert build_strategist_spec().identity_gate is require_registered_wdk_login


def test_it_declares_the_state_types_its_checkpoints_carry() -> None:
    declared = set(build_strategist_spec().checkpoint_types)

    assert {"StrategyDomainState", "OperationalSpec", "SeparationOffer"} <= {
        t.__name__ for t in declared
    }
