"""The seam that answers a service refusal to the model instead of the user."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any
from unittest.mock import MagicMock
from uuid import UUID, uuid4

import pytest
from pydantic_ai import Agent
from pydantic_ai.exceptions import ModelRetry
from pydantic_ai.messages import (
    ModelMessage,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.tools import ToolDefinition
from pydantic_ai.toolsets.function import FunctionToolset
from veupathdb.domain.parameters import VocabOption, entries_or_refusal
from veupathdb.errors import ValidationError

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.single.agent import build_single_agent
from strategist.ai.tools.standalone import control_sets
from strategist.domain.refusal import RefusalKey
from strategist.persistence.models import ControlSet
from strategist.platform.errors import (
    AppError,
    ErrorCode,
    InternalError,
    NotFoundError,
    ProviderKeyError,
    ProviderKeyRefusedError,
    ProviderKeyUnreadableError,
    ProviderNotConfiguredError,
    SiteUnavailableError,
    UnauthorizedError,
    site_failure_reason,
)
from strategist.platform.refusals import (
    LISTS_THE_IDS,
    CallerSuppliedIds,
    KeyedRefusalToolset,
    ServiceRefusalRetry,
    agent_capabilities,
)
from strategist.services.control_sets import ControlSetService
from strategist.services.gene_sets.operations import GeneSetService
from strategist.tests._support.database import detached_session
from strategist.tests._support.gene_set_store import InMemoryGeneSetStore
from strategist.tests._support.run_context import lead_run_context
from strategist.tests._support.streamed_model import streamed
from strategist.tests._support.sub_agents import agent_tool_names

_TOOL = "read_control_set"
_MISSING_GENE_SET = "d6edd975-f6d9-482e-bc50-3d666b55227f"
_LIVE_CONTROL_SET = "3f2b1c04-0d55-4a19-9c6a-7c1f5f2a8b31"


def _not_found() -> NotFoundError:
    return NotFoundError(detail=f"Gene set not found: {_MISSING_GENE_SET}")


def _call(tool_name: str) -> ToolCallPart:
    return ToolCallPart(tool_name=tool_name, args={}, tool_call_id="tc_1")


def _tool_def(name: str) -> ToolDefinition:
    return ToolDefinition(name=name, description="test", parameters_json_schema={})


async def _route(error: Exception, args: dict[str, Any]) -> Any:
    capability: ServiceRefusalRetry[Any] = ServiceRefusalRetry()
    return await capability.on_tool_execute_error(
        MagicMock(),
        call=_call(_TOOL),
        tool_def=_tool_def(_TOOL),
        args=args,
        error=error,
    )


@pytest.mark.asyncio
async def test_a_missing_id_names_the_tool_that_lists_the_ids() -> None:
    with pytest.raises(ModelRetry) as caught:
        await _route(_not_found(), {"gene_set_id": _MISSING_GENE_SET})

    message = str(caught.value)
    assert ErrorCode.NOT_FOUND in message
    assert _MISSING_GENE_SET in message
    assert "list_gene_sets" in message


@pytest.mark.asyncio
async def test_a_refusal_without_an_id_argument_states_its_code() -> None:
    with pytest.raises(ModelRetry) as caught:
        await _route(_not_found(), {})

    message = str(caught.value)
    assert ErrorCode.NOT_FOUND in message
    assert "list_gene_sets" not in message


@pytest.mark.asyncio
async def test_only_the_missing_id_is_blamed() -> None:
    """A call that carries two ids blames the one the refusal names."""
    with pytest.raises(ModelRetry) as caught:
        await _route(
            _not_found(),
            {"gene_set_id": _MISSING_GENE_SET, "control_set_id": _LIVE_CONTROL_SET},
        )

    message = str(caught.value)
    assert "list_gene_sets" in message
    assert "list_control_sets" not in message
    assert _LIVE_CONTROL_SET not in message


@pytest.mark.asyncio
async def test_a_site_that_is_down_is_not_retried() -> None:
    """Retrying an outage spends the turn's budget on a service that cannot answer."""
    with pytest.raises(SiteUnavailableError):
        await _route(SiteUnavailableError("plasmodb", "ConnectError"), {})


@pytest.mark.asyncio
async def test_a_sign_in_refusal_is_not_retried() -> None:
    """No argument the model can choose passes an identity refusal."""
    with pytest.raises(UnauthorizedError):
        await _route(UnauthorizedError(code=ErrorCode.WDK_LOGIN_REQUIRED), {})


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "refusal",
    [
        ProviderKeyRefusedError("OpenAI"),
        ProviderKeyUnreadableError("OpenAI"),
        ProviderNotConfiguredError("Google"),
    ],
    ids=["refused", "unreadable", "no payer"],
)
async def test_a_key_refusal_is_not_retried(refusal: ProviderKeyError) -> None:
    """No argument the model can choose pays for a model nobody may pay for."""
    with pytest.raises(type(refusal)):
        await _route(refusal, {})


def _one_call_then_text(text: str) -> Callable[..., ModelResponse]:
    """A model that calls the registered tool with the measured id, then answers."""
    calls: list[int] = []

    def _respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        del messages, info
        calls.append(len(calls))
        if len(calls) > 1:
            return ModelResponse(parts=[TextPart(content=text)])
        return ModelResponse(
            parts=[
                ToolCallPart(
                    tool_name=_TOOL,
                    args={"control_set_id": _LIVE_CONTROL_SET},
                    tool_call_id=f"tc_{len(calls)}",
                )
            ]
        )

    return _respond


def _lead_toolset_agent(respond: Callable[..., ModelResponse]) -> Agent[LeadDeps, str]:
    """One registered Lead tool under the seam, on the Lead's own deps."""
    return Agent(
        FunctionModel(respond),
        deps_type=LeadDeps,
        toolsets=[FunctionToolset[LeadDeps](tools=[control_sets.read_control_set])],
        capabilities=[ServiceRefusalRetry[LeadDeps]()],
        retries=3,
    )


def _deps() -> LeadDeps:
    return lead_run_context(
        user_prompt="import my controls",
        db_session_factory=detached_session,
    ).deps


def _refusing_service(monkeypatch: pytest.MonkeyPatch, error: AppError) -> None:
    async def _refuse(
        session: object, control_set_id: UUID, user_id: object
    ) -> ControlSet:
        del session, control_set_id, user_id
        raise error

    monkeypatch.setattr(control_sets, "get_control_set", _refuse)


@pytest.mark.foreign_tool_names(
    "the test agent holds one Lead tool without its listing tool"
)
@pytest.mark.asyncio
async def test_a_turn_whose_tool_refuses_an_id_still_answers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The refusal ends the tool call, not the turn."""
    _refusing_service(
        monkeypatch,
        NotFoundError(detail=f"Control set not found: {_LIVE_CONTROL_SET}"),
    )
    agent = _lead_toolset_agent(_one_call_then_text("listed the control sets"))

    result = await agent.run("import my controls", deps=_deps())

    assert result.output == "listed the control sets"


@pytest.mark.foreign_tool_names(
    "the test agent holds one Lead tool without its listing tool"
)
@pytest.mark.asyncio
async def test_a_keyed_lead_toolset_charges_the_refused_id_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _refusing_service(
        monkeypatch,
        NotFoundError(detail=f"Control set not found: {_LIVE_CONTROL_SET}"),
    )
    deps = _deps()
    toolsets = [
        KeyedRefusalToolset(
            wrapped=FunctionToolset[LeadDeps](tools=[control_sets.read_control_set])
        )
    ]
    agent: Agent[LeadDeps, str] = Agent(
        streamed(_one_call_then_text("listed the control sets")),
        deps_type=LeadDeps,
        toolsets=toolsets,
        capabilities=agent_capabilities([], toolsets=toolsets),
        retries=1,
    )

    result = await agent.run("import my controls", deps=deps)

    (refused,) = [
        part
        for message in result.all_messages()
        for part in message.parts
        if isinstance(part, ToolReturnPart)
    ]
    assert refused.outcome == "failed"
    assert "list_control_sets" in str(refused.content)
    missing = RefusalKey(check=_TOOL, criterion=f"control_set_id={_LIVE_CONTROL_SET}")
    assert deps.refusal_book.ledger.used(missing) == 1


@pytest.mark.foreign_tool_names(
    "the test agent holds one Lead tool without its listing tool"
)
@pytest.mark.asyncio
async def test_an_invariant_failure_stays_loud(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A 500 is not a call another call can pass, so it ends the run."""
    _refusing_service(monkeypatch, InternalError(detail="the store is unreadable"))
    agent = _lead_toolset_agent(_one_call_then_text("recovered"))

    with pytest.raises(InternalError):
        await agent.run("import my controls", deps=_deps())


@pytest.mark.foreign_tool_names(
    "the test agent holds one Lead tool without its listing tool"
)
@pytest.mark.asyncio
async def test_a_turn_whose_tool_carries_a_defect_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A bug is not a correctable call, so it ends the run."""

    async def _bug(
        session: object, control_set_id: UUID, user_id: object
    ) -> ControlSet:
        del session, control_set_id, user_id
        msg = "unsupported operand"
        raise TypeError(msg)

    monkeypatch.setattr(control_sets, "get_control_set", _bug)
    agent = _lead_toolset_agent(_one_call_then_text("recovered"))

    with pytest.raises(TypeError):
        await agent.run("import my controls", deps=_deps())


class _NoControlSetRow:
    """The repository answer for a control set the account does not hold."""

    async def get_by_id(self, control_set_id: UUID) -> ControlSet | None:
        del control_set_id
        return None


async def _seam_message(error: AppError, args: dict[str, Any]) -> str:
    with pytest.raises(ModelRetry) as caught:
        await _route(error, args)
    return str(caught.value)


@pytest.mark.asyncio
async def test_the_control_set_service_refusal_names_its_listing_tool(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The refusal the service raises, not a copy of it, carries the id."""
    missing = uuid4()
    service = ControlSetService(MagicMock())
    monkeypatch.setattr(service, "_repo", _NoControlSetRow())

    with pytest.raises(NotFoundError) as refused:
        await service.get(missing, uuid4())

    message = await _seam_message(refused.value, {"control_set_id": str(missing)})
    assert str(missing) in message
    assert "list_control_sets" in message


@pytest.mark.asyncio
async def test_a_control_set_id_read_as_a_uuid_names_its_listing_tool(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The validated arguments hold the id as a UUID, and the refusal still names it."""
    missing = uuid4()
    service = ControlSetService(MagicMock())
    monkeypatch.setattr(service, "_repo", _NoControlSetRow())

    with pytest.raises(NotFoundError) as refused:
        await service.get(missing, uuid4())

    message = await _seam_message(refused.value, {"control_set_id": missing})
    assert f"control_set_id={str(missing)!r} names nothing" in message
    assert "list_control_sets" in message


@pytest.mark.asyncio
async def test_the_gene_set_service_refusal_names_its_listing_tool() -> None:
    """The refusal the service raises, not a copy of it, carries the id."""

    service = GeneSetService(InMemoryGeneSetStore())

    with pytest.raises(NotFoundError) as refused:
        await service.get_for_user(uuid4(), _MISSING_GENE_SET)

    message = await _seam_message(refused.value, {"gene_set_id": _MISSING_GENE_SET})
    assert _MISSING_GENE_SET in message
    assert "list_gene_sets" in message


def test_every_read_id_has_a_listing_tool() -> None:
    """An id the seam reads without a listing tool produces guidance with a hole."""
    assert set(CallerSuppliedIds.model_fields) == set(LISTS_THE_IDS)


def test_every_named_listing_tool_is_callable_by_the_lead() -> None:
    """Guidance that names a tool the Lead cannot call is guidance it cannot take."""
    reachable = agent_tool_names(build_single_agent())
    assert set(LISTS_THE_IDS.values()) <= reachable


def test_a_sign_in_the_site_did_not_answer_says_so_in_words() -> None:
    """A refusal names what happened, never the exception class behind it."""
    refusal = SiteUnavailableError("plasmodb", site_failure_reason(ConnectionError()))

    assert (
        refusal.detail
        == "Could not connect to plasmodb (the site could not be reached)."
    )


def test_a_sign_in_that_timed_out_says_the_site_did_not_answer() -> None:
    """A budget stop and a refused connection read differently."""
    refusal = SiteUnavailableError("toxodb", site_failure_reason(TimeoutError()))

    assert (
        refusal.detail
        == "Could not connect to toxodb (the site did not answer in time)."
    )


def _bad_vocab_error() -> Exception:
    try:
        entries_or_refusal(
            "organism",
            [
                VocabOption(
                    value="Plasmodium falciparum 3D7",
                    display="Plasmodium falciparum 3D7",
                ),
                VocabOption(
                    value="Plasmodium falciparum Dd2",
                    display="Plasmodium falciparum Dd2",
                ),
            ],
            ["Plasmodium falciparum"],
        )
    except ValidationError as exc:
        return exc
    pytest.fail("entries_or_refusal did not raise")


@pytest.mark.asyncio
async def test_service_refusal_retry_turns_veupathdb_validation_error_into_retry() -> (
    None
):
    error = _bad_vocab_error()
    with pytest.raises(ModelRetry) as caught:
        await _route(error, {"organism": "Plasmodium falciparum"})

    message = str(caught.value)
    assert "Plasmodium falciparum 3D7" in message


@pytest.mark.foreign_tool_names("test tool raises VEuPathDB VocabularyEntryError")
@pytest.mark.asyncio
async def test_keyed_refusal_toolset_charges_veupathdb_validation_error() -> None:
    def _refusing_lookup(organism: str) -> str:
        del organism
        raise _bad_vocab_error()

    deps = _deps()
    toolsets = [
        KeyedRefusalToolset(wrapped=FunctionToolset[LeadDeps](tools=[_refusing_lookup]))
    ]
    agent: Agent[LeadDeps, str] = Agent(
        streamed(
            lambda messages, info: (
                ModelResponse(parts=[TextPart(content="corrected")])
                if any(isinstance(p, ToolReturnPart) for m in messages for p in m.parts)
                else ModelResponse(
                    parts=[
                        ToolCallPart(
                            tool_name="_refusing_lookup",
                            args={"organism": "Plasmodium falciparum"},
                        )
                    ]
                )
            )
        ),
        deps_type=LeadDeps,
        toolsets=toolsets,
        capabilities=agent_capabilities([], toolsets=toolsets),
        retries=1,
    )

    result = await agent.run("lookup organism", deps=deps)

    assert result.output == "corrected"
    (refused,) = [
        part
        for message in result.all_messages()
        for part in message.parts
        if isinstance(part, ToolReturnPart)
    ]
    assert "Plasmodium falciparum 3D7" in str(refused.content)
    assert (
        deps.refusal_book.ledger.used(
            RefusalKey(check="_refusing_lookup", parameter="organism")
        )
        == 1
    )
