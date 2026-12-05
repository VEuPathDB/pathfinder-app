from __future__ import annotations

import json
from collections.abc import AsyncIterator, Collection
from typing import Any
from unittest.mock import AsyncMock
from uuid import UUID, uuid4

import pytest
from assistant_core.spec import turn_input
from langgraph.checkpoint.memory import InMemorySaver
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
)
from pydantic_ai.models.function import (
    AgentInfo,
    DeltaToolCall,
    DeltaToolCalls,
    FunctionModel,
)
from pydantic_ai.ui.vercel_ai.request_types import ToolApprovalResponded
from veupathdb.domain import SearchContext
from veupathdb.domain.parameters import VocabLookup
from veupathdb.wdk import WDKSearchResponse
from veupathdb_mcp import catalog
from veupathdb_mcp.catalog import OrganismHolders, ParameterInfo

from strategist.ai.explore.explore_agent import ExploreAgent
from strategist.ai.explore.explore_model import LeadModelContext
from strategist.ai.graph import apply_row_node, builder, explore_node, nodes, route_node
from strategist.ai.graph.state import PipelineState, StrategyDomainState
from strategist.ai.graph.turn_records import TurnMarkers
from strategist.ai.tools.standalone import catalog_discovery
from strategist.domain.follow_ups import (
    ClickedRow,
    FollowUpRow,
    FollowUpRows,
    RowOutcome,
)
from strategist.domain.strategy.revision import step_revision
from strategist.services.site_routes import new_conversation_url, portal_site_id
from strategist.services.strategies import organism_elsewhere
from strategist.services.strategies.organism_elsewhere import refused_write_error
from strategist.tests._support.explore_turns import (
    ExploreDoubles,
    install_explore_doubles,
)
from strategist.tests._support.organism_holders import held_as
from strategist.tests._support.qa_recording import client_recording
from strategist.tests._support.recorded_searches import suite_search
from strategist.tests._support.refused_organism import refusal_naming
from strategist.tests._support.run_context import turn_runtime
from strategist.tests._support.strategy_judge_reply import judge_reply
from strategist.tests.unit.ai._row_catalog import install_row_catalog
from strategist.tests.unit.ai._single_thread import (
    SingleThread,
    mock_turn,
    replies,
    stub_api,
)
from strategist.tests.unit.ai._single_turns import asked, held_strategy
from strategist.tests.unit.ai.tools._strategy_edit_stubs import leaf, session_with
from strategist_scripted.models.single_arcs import SINGLE_ECHO

__all__ = ["asked", "mock_turn", "stub_api"]

_ORTHOLOGS = WDKSearchResponse.model_validate(
    client_recording("search_genes_by_orthologs").json_body()
).search_data
_TAXON = suite_search("search_genes_by_taxon")
_TOXO = "Toxoplasma gondii ME49"
_MESSAGE = UUID(int=41)


def _links() -> list[str]:
    return [new_conversation_url("toxodb"), new_conversation_url(portal_site_id())]


def _vouched(doubles: ExploreDoubles) -> list[str]:
    parts = doubles.of_type("data-reply-links")
    return list(dict.fromkeys(link for part in parts for link in part["data"]["links"]))


def _toxo_on_toxodb(monkeypatch: pytest.MonkeyPatch, search: Any) -> None:
    async def _listed(_site_id: str, names: Collection[str]) -> dict[str, str]:
        return dict.fromkeys(names, "transcript")

    monkeypatch.setattr(
        catalog,
        "sites_holding_organisms",
        held_as(OrganismHolders(sites=["toxodb"])),
    )
    monkeypatch.setattr(organism_elsewhere, "search_record_types", _listed)
    monkeypatch.setattr(
        catalog, "read_search_definition", AsyncMock(return_value=search)
    )


def test_a_route_link_is_kept_in_the_checkpoint() -> None:
    markers = TurnMarkers(message_id=_MESSAGE, route_links=_links())
    domain = StrategyDomainState(turn_markers=markers)

    kept = StrategyDomainState.model_validate(domain.model_dump())

    assert kept.markers_for(_MESSAGE).route_links == _links()


@pytest.mark.usefixtures("stub_api")
async def test_a_clicked_row_refused_for_another_sites_organism_links_it(
    mock_turn: ExploreDoubles, monkeypatch: pytest.MonkeyPatch
) -> None:
    _toxo_on_toxodb(monkeypatch, _ORTHOLOGS)
    install_row_catalog(monkeypatch)
    session = session_with(leaf("a"), {"a": 100})
    held = session.get_graph(None)
    assert held is not None
    row = FollowUpRow(
        id="r1",
        label=f"Set Organism to {_TOXO}",
        kind="change_value",
        target_step_id="a",
        action_words=f"Set Organism to {_TOXO}",
        parameters={"organism": [_TOXO]},
        target_revision=step_revision(held.steps, "a"),
    )

    async def _refused(clicked: FollowUpRow, *_args: object) -> RowOutcome:
        said = await refused_write_error(
            SearchContext("plasmodb", "transcript", "GenesByOrthologs"),
            refusal_naming("organism", _TOXO),
        )
        return RowOutcome.refused(clicked, said)

    monkeypatch.setattr(apply_row_node, "apply_the_row", _refused)

    await SingleThread(session).send(
        message_id=_MESSAGE,
        user_prompt=row.label,
        clicked_row=ClickedRow(row_id=row.id, message_id=_MESSAGE),
        domain=StrategyDomainState(follow_ups=FollowUpRows().replaced_by([row])),
    )

    assert replies(mock_turn).startswith(SINGLE_ECHO)
    assert _vouched(mock_turn) == _links()


_READ = "call-read"
_BUILD = "call-build"
_READ_ARGS: dict[str, Any] = {
    "search_name": "GenesByTaxon",
    "parameter_id": "organism",
    "query": [_TOXO],
    "reason": "to find the organism",
}
_BUILD_ARGS: dict[str, Any] = {
    "root": {"searchName": "GenesByTaxon"},
    "reason": "to start over",
}
_BUILT = "Built it."


def _returned(messages: list[ModelMessage], tool_name: str) -> bool:
    return any(
        isinstance(part, ToolReturnPart) and part.tool_name == tool_name
        for message in messages
        if isinstance(message, ModelRequest)
        for part in message.parts
    )


def _next(messages: list[ModelMessage]) -> tuple[str, str, dict[str, Any]] | None:
    if not _returned(messages, "get_parameter_options"):
        return ("get_parameter_options", _READ, _READ_ARGS)
    if not _returned(messages, "build_strategy"):
        return ("build_strategy", _BUILD, _BUILD_ARGS)
    return None


def _answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
    judged = judge_reply(info)
    if judged is not None:
        return judged
    match _next(messages):
        case (name, call_id, args):
            return ModelResponse(parts=[ToolCallPart(name, args, tool_call_id=call_id)])
        case None:
            return ModelResponse(parts=[TextPart(_BUILT)])


async def _stream(
    messages: list[ModelMessage], info: AgentInfo
) -> AsyncIterator[str | DeltaToolCalls]:
    del info
    match _next(messages):
        case (name, call_id, args):
            yield {
                0: DeltaToolCall(
                    name=name, json_args=json.dumps(args), tool_call_id=call_id
                )
            }
        case None:
            yield _BUILT


def _model(agent: ExploreAgent, **_settings: object) -> LeadModelContext:
    return LeadModelContext(
        override=agent.override(model=FunctionModel(_answer, stream_function=_stream)),
        model_id="function:read-then-build",
        reasoning_effort=None,
    )


@pytest.fixture
def read_then_build(monkeypatch: pytest.MonkeyPatch) -> ExploreDoubles:
    doubles = install_explore_doubles(monkeypatch)
    monkeypatch.setattr(explore_node, "resolve_explore_model_context", _model)

    async def _flags(*_args: object) -> bool:
        return False

    async def _nothing(*_args: object, **_kwargs: object) -> None:
        return None

    monkeypatch.setattr(route_node, "read_off_topic", _flags)
    monkeypatch.setattr(route_node, "charge_spend", _nothing)
    monkeypatch.setattr(nodes, "write_turn_message", _nothing)
    monkeypatch.setattr(route_node, "get_stream_writer", lambda: lambda _p: None)
    monkeypatch.setattr(
        catalog_discovery,
        "read_parameter_options",
        AsyncMock(
            return_value=ParameterInfo(
                name="organism",
                display_name="Organism",
                type="multi-pick-vocabulary",
                required=True,
                is_visible=True,
                organism_param=True,
                site_set=False,
                help="Select organism(s) you wish to query against.",
                vocab_lookup=VocabLookup(terms=[_TOXO]),
            )
        ),
    )
    _toxo_on_toxodb(monkeypatch, _TAXON)
    return doubles


def _turn(conversation_id: UUID, user_id: UUID, **fields: Any) -> Any:
    return turn_input(
        PipelineState(
            conversation_id=conversation_id,
            user_id=user_id,
            site_id="plasmodb",
            mode="build",
            user_message_id=_MESSAGE,
            **fields,
        )
    )


@pytest.mark.usefixtures("asked", "stub_api")
async def test_a_link_read_before_a_card_is_vouched_for_after_the_resume(
    read_then_build: ExploreDoubles,
) -> None:
    session = held_strategy()
    conversation_id, user_id = uuid4(), uuid4()
    context = turn_runtime(strategy_session=session, user_id=user_id)
    graph = builder.build_strategist_graph(InMemorySaver())
    config: Any = {"configurable": {"thread_id": str(conversation_id)}}
    await graph.ainvoke(
        _turn(conversation_id, user_id, user_prompt=f"Genes of {_TOXO}"),
        config=config,
        context=context,
    )
    assert (await graph.aget_state(config)).values["pending_approval"] is not None
    read_then_build.payloads.clear()

    await graph.ainvoke(
        _turn(
            conversation_id,
            user_id,
            approval_responses={_BUILD: ToolApprovalResponded(id="a-1", approved=True)},
        ),
        config=config,
        context=context,
    )

    assert _vouched(read_then_build) == _links()
