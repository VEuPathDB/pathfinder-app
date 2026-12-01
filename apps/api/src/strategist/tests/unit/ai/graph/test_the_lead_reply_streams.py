"""The Lead's reply is streamed out of the call it answers with: an attempt the
contract refuses on its structure is never shown, an attempt the validator
retries is withdrawn, and the call stays in the trace without its prose."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Sequence
from typing import Any
from uuid import uuid4

import pytest
from pydantic import BaseModel, ConfigDict, Field
from pydantic_ai.messages import ModelMessage, ModelRequest, ModelResponse, ToolCallPart
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, FunctionModel
from pydantic_ai.ui.vercel_ai.response_types import (
    BaseChunk,
    MessageMetadataChunk,
    ToolInputAvailableChunk,
    ToolInputDeltaChunk,
    ToolInputErrorChunk,
    ToolInputStartChunk,
    ToolOutputAvailableChunk,
    ToolOutputErrorChunk,
)

from strategist.ai.graph import _lead_model
from strategist.ai.graph._lead_capture import LeadRunCapture
from strategist.ai.graph._lead_reply_gate import LeadReplyGate
from strategist.ai.graph._reply_stream import ReplyStream
from strategist.ai.graph.lead_node import _drive_lead_stream
from strategist.ai.lead.lead_agent import LEAD_ANSWER_TOOL, build_lead_agent
from strategist.ai.lead.sub_agent_tools import LeadDeps
from strategist.ai.lead.turn_contract import LeadResponse
from strategist.domain.turn_facts import TurnFacts
from strategist.domain.withdrawn_text import ShownText, is_withdrawn
from strategist.tests._support.scripted import scripted_with
from strategist.tests._support.scripted_reading import read_as
from strategist.tests.unit.ai.graph._approval_turn import Collector
from strategist.tests.unit.ai.graph.test_lead_turn_budget import _deps, _state
from strategist.tests.unit.ai.lead._turn_contract_cases import (
    AN_ESSAY,
    REDIRECT,
    building_deps,
    reading_deps,
)

_PIECE = 8
_REPLY = (
    "The signal peptide step keeps 479 genes, and the transmembrane step "
    "leaves 61 of them."
)
_DRAFT = "A first draft the contract refuses before its prose."


class _Text(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    type: str
    id: str = ""
    delta: str = ""
    provider_metadata: dict[str, Any] | None = Field(
        default=None, alias="providerMetadata"
    )


def _requests(messages: list[ModelMessage]) -> int:
    return sum(isinstance(message, ModelRequest) for message in messages)


def _answering(proses: Sequence[str]) -> FunctionModel:
    """Answers each request with the next prose, its arguments in pieces."""

    def _call(messages: list[ModelMessage]) -> ToolCallPart:
        prose = proses[min(_requests(messages), len(proses)) - 1]
        return ToolCallPart(
            tool_name=LEAD_ANSWER_TOOL,
            args={"nextState": "await_user", "prose": prose},
            tool_call_id=f"call_answer_{uuid4().hex[:8]}",
        )

    def _respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        del info
        return ModelResponse(parts=[_call(messages)])

    async def _stream(
        messages: list[ModelMessage], info: AgentInfo
    ) -> AsyncIterator[dict[int, DeltaToolCall]]:
        del info
        call = _call(messages)
        args = call.args_as_json_str()
        yield {0: DeltaToolCall(name=call.tool_name, tool_call_id=call.tool_call_id)}
        for at in range(0, len(args), _PIECE):
            yield {0: DeltaToolCall(json_args=args[at : at + _PIECE])}

    return FunctionModel(_respond, stream_function=_stream, model_name="scripted")


def _turn(
    monkeypatch: pytest.MonkeyPatch,
    proses: Sequence[str],
    classification: str,
    prompt: str = "",
    **reading: object,
) -> tuple[LeadRunCapture, list[_Text], Collector]:
    read_as(monkeypatch, classification, **reading)
    model = _answering(proses)
    monkeypatch.setattr(_lead_model, "scripted", scripted_with(model=lambda: model))
    state = _state()
    state.user_prompt = prompt or state.user_prompt
    capture = LeadRunCapture()
    writer = Collector()
    emitted: Any = writer
    asyncio.run(
        _drive_lead_stream(
            state=state,
            agent=build_lead_agent(),
            deps=_deps(state),
            capture=capture,
            writer=emitted,
            message_id=uuid4(),
        )
    )
    texts = [
        _Text.model_validate(p["chunk"])
        for p in writer.payloads
        if "chunk" in p and str(p["chunk"]["type"]).startswith("text-")
    ]
    return capture, texts, writer


def _parts(texts: Sequence[_Text]) -> list[tuple[str, bool]]:
    """Each text part's whole text and whether it was withdrawn."""
    joined: dict[str, str] = {}
    withdrawn: dict[str, bool] = {}
    for text in texts:
        joined[text.id] = joined.get(text.id, "") + text.delta
        if text.type == "text-end":
            withdrawn[text.id] = is_withdrawn(text.provider_metadata)
    return [(joined[part], withdrawn[part]) for part in joined]


def _answer_call(writer: Collector) -> list[tuple[str, object]]:
    """Each chunk of the answer call the trace shows, with the input it carries."""
    called = {
        p["chunk"]["toolCallId"]
        for p in writer.payloads
        if p["chunk"].get("toolName") == LEAD_ANSWER_TOOL
    }
    return [
        (p["chunk"]["type"], p["chunk"].get("input"))
        for p in writer.payloads
        if p["chunk"].get("toolCallId") in called
        and str(p["chunk"]["type"]).startswith("tool-")
    ]


def test_the_reply_streams_and_the_answer_call_shows_no_prose(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    capture, texts, writer = _turn(monkeypatch, [_REPLY], "follow_up_question")

    deltas = [text for text in texts if text.type == "text-delta"]
    assert (len(deltas) > 1, _parts(texts), _answer_call(writer)) == (
        True,
        [(_REPLY, False)],
        [
            ("tool-input-start", None),
            ("tool-input-available", {"nextState": "await_user", "askedQuestions": []}),
            ("tool-output-available", None),
        ],
    )
    assert capture.shown_reply is capture.response


def test_an_attempt_the_contract_refuses_on_its_structure_is_never_shown(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    capture, texts, _ = _turn(
        monkeypatch,
        [_DRAFT, _REPLY],
        "follow_up_question",
        prompt="Use PF3D7_1133400 as my positive control.",
        namedControls={"positiveIds": ["PF3D7_1133400"], "negativeIds": []},
    )

    assert capture.response is not None
    assert (capture.response.prose, _parts(texts)) == (_REPLY, [(_REPLY, False)])


def test_an_attempt_the_validator_retries_is_withdrawn_and_the_retry_shown(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, texts, _ = _turn(monkeypatch, [AN_ESSAY, REDIRECT], "off_topic")

    assert _parts(texts) == [(AN_ESSAY, True), (REDIRECT, False)]


def _gate(deps: LeadDeps, capture: LeadRunCapture) -> LeadReplyGate:
    return LeadReplyGate(
        reply=ReplyStream(show_facts=TurnFacts, name="lead-prose"),
        deps=deps,
        capture=capture,
        answer_tool=LEAD_ANSWER_TOOL,
    )


def _answered(prose: str, *, accepted: bool) -> list[BaseChunk]:
    args = LeadResponse(prose=prose).model_dump_json(by_alias=True)
    outcome: BaseChunk = (
        ToolOutputAvailableChunk(
            tool_call_id="call_a", output="Final result processed."
        )
        if accepted
        else ToolOutputErrorChunk(tool_call_id="call_a", error_text="Retry.")
    )
    return [
        ToolInputStartChunk(tool_call_id="call_a", tool_name=LEAD_ANSWER_TOOL),
        *(
            ToolInputDeltaChunk(
                tool_call_id="call_a", input_text_delta=args[at : at + 8]
            )
            for at in range(0, len(args), 8)
        ),
        ToolInputAvailableChunk(
            tool_call_id="call_a",
            tool_name=LEAD_ANSWER_TOOL,
            input=LeadResponse(prose=prose).model_dump(by_alias=True),
        ),
        outcome,
        MessageMetadataChunk(message_metadata={}),
    ]


def _written(gate: LeadReplyGate, chunks: Sequence[BaseChunk]) -> list[BaseChunk]:
    return [kept for chunk in chunks for kept in gate.admit(chunk)]


def test_an_answer_that_owes_the_runtime_check_streams_nothing() -> None:
    deps = building_deps(verified=False)
    capture = LeadRunCapture(response=LeadResponse(prose=_REPLY))

    written = _written(_gate(deps, capture), _answered(_REPLY, accepted=True))

    assert [
        _Text.model_validate(c.model_dump(by_alias=True)).type for c in written
    ] == [
        "tool-input-start",
        "tool-input-available",
        "tool-output-available",
        "message-metadata",
    ]
    assert capture.shown_reply is None


def test_a_streamed_answer_the_validator_refuses_is_withdrawn() -> None:
    written = _written(
        _gate(reading_deps(), LeadRunCapture()), _answered(_REPLY, accepted=False)
    )
    texts = [_Text.model_validate(c.model_dump(by_alias=True)) for c in written]
    shown = ShownText()
    for text in texts:
        shown.read(text.type, text.id, text.delta, text.provider_metadata)

    assert ([text.type for text in texts][-3:], shown.text()) == (
        ["text-end", "tool-output-error", "message-metadata"],
        "",
    )


def test_a_refused_answer_call_shows_no_prose() -> None:
    unreadable = '{"nextState":"await_user","prose":"' + _REPLY
    written = _written(
        _gate(reading_deps(), LeadRunCapture()),
        [
            ToolInputStartChunk(tool_call_id="call_a", tool_name=LEAD_ANSWER_TOOL),
            ToolInputErrorChunk(
                tool_call_id="call_a",
                tool_name=LEAD_ANSWER_TOOL,
                input={"INVALID_JSON": unreadable},
                error_text=f"Invalid JSON: {unreadable}",
            ),
        ],
    )

    assert [c.model_dump(by_alias=True, exclude_none=True) for c in written] == [
        {
            "type": "tool-input-start",
            "toolCallId": "call_a",
            "toolName": LEAD_ANSWER_TOOL,
        },
        {
            "type": "tool-input-error",
            "toolCallId": "call_a",
            "toolName": LEAD_ANSWER_TOOL,
            "input": {},
            "errorText": "Sent with arguments the answer does not accept.",
        },
    ]
