"""An empty or unusable model response is attempted again before any of it is
shown; a refused request is not; a stream cut off before its end fails the run."""

from __future__ import annotations

from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from typing import Any

import pytest
from assistant_core.conversation.vercel_adapter import PhaseStreamEmitter
from pydantic_ai import Agent
from pydantic_ai.exceptions import (
    ModelAPIError,
    ModelEmptyResponseError,
    ModelHTTPError,
    ModelInvalidResponseError,
)
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart
from pydantic_ai.models import ModelRequestParameters, StreamedResponse
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.settings import ModelSettings
from pydantic_ai.ui.vercel_ai.response_types import (
    BaseChunk,
    TextDeltaChunk,
    TextEndChunk,
    TextStartChunk,
)

from strategist.ai.graph._reply_stream import ExploreReplyGate, ReplyStream
from strategist.domain.turn_facts import TurnFacts
from strategist.domain.withdrawn_text import is_withdrawn
from strategist.platform.model_attempts import STREAM_ENDED_EARLY
from strategist.platform.refusals import agent_capabilities

_ANSWER = "Three kinases are expressed in the liver stage."


class _Attempts:
    def __init__(self, failures: Sequence[Exception]) -> None:
        self.failures = list(failures)
        self.sent = 0

    def answer(self, messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        del messages, info
        self.sent += 1
        if self.failures:
            raise self.failures.pop(0)
        return ModelResponse(parts=[TextPart(_ANSWER)])

    async def stream(
        self, messages: list[ModelMessage], info: AgentInfo
    ) -> AsyncIterator[str]:
        del messages, info
        self.sent += 1
        if self.failures:
            raise self.failures.pop(0)
        first, *rest = _ANSWER.split(" ")
        yield first
        for word in rest:
            yield f" {word}"


class _EndsEarly(FunctionModel):
    @asynccontextmanager
    async def request_stream(
        self,
        messages: list[ModelMessage],
        model_settings: ModelSettings | None,
        model_request_parameters: ModelRequestParameters,
        run_context: Any | None = None,
    ) -> AsyncIterator[StreamedResponse]:
        async with super().request_stream(
            messages, model_settings, model_request_parameters, run_context
        ) as response:
            response.state = "incomplete"
            yield response


def _accepted() -> str:
    return _ANSWER


async def _drain(agent: Agent[None, str]) -> None:
    async with agent.run_stream_events("Which kinases?") as events:
        async for _ in events:
            pass


def _agent(model: FunctionModel) -> Agent[None, str]:
    return Agent(model, capabilities=agent_capabilities([], toolsets=[]))


async def _shown(agent: Agent[None, str]) -> list[BaseChunk]:
    gate = ExploreReplyGate(
        reply=ReplyStream(show_facts=TurnFacts, name="explore-reply"),
        accepted=_accepted,
        held=lambda: False,
    )
    emitter = PhaseStreamEmitter(message_id="m1")
    async with agent.run_stream_events("Which kinases?") as events:
        return [
            shown
            async for chunk in emitter.chunks(events)
            for shown in gate.admit(chunk)
        ]


@pytest.mark.parametrize(
    "failure",
    [
        ModelEmptyResponseError("luna", "Streamed response ended without content"),
        ModelInvalidResponseError("luna", "The completion does not match the schema"),
    ],
)
async def test_an_empty_or_unusable_response_is_sent_again_and_answers(
    failure: Exception,
) -> None:
    attempts = _Attempts([failure])

    chunks = await _shown(
        _agent(FunctionModel(attempts.answer, stream_function=attempts.stream))
    )

    starts = [chunk for chunk in chunks if isinstance(chunk, TextStartChunk)]
    ends = [chunk for chunk in chunks if isinstance(chunk, TextEndChunk)]
    text = "".join(c.delta for c in chunks if isinstance(c, TextDeltaChunk))
    assert attempts.sent == 2
    assert (len(starts), text) == (1, _ANSWER)
    assert [is_withdrawn(end.provider_metadata) for end in ends] == [False]


async def test_a_refused_request_is_sent_once() -> None:
    attempts = _Attempts([ModelHTTPError(status_code=400, model_name="luna")])

    with pytest.raises(ModelHTTPError):
        await _agent(
            FunctionModel(attempts.answer, stream_function=attempts.stream)
        ).run("Which kinases?")

    assert attempts.sent == 1


async def test_a_stream_cut_off_before_its_end_fails_the_run() -> None:
    attempts = _Attempts([])
    agent = _agent(_EndsEarly(attempts.answer, stream_function=attempts.stream))

    with pytest.raises(ModelAPIError) as raised:
        await _drain(agent)

    assert (attempts.sent, raised.value.message) == (1, STREAM_ENDED_EARLY)


async def test_the_draft_of_a_cut_off_stream_ends_withdrawn() -> None:
    attempts = _Attempts([])

    chunks = await _shown(
        _agent(_EndsEarly(attempts.answer, stream_function=attempts.stream))
    )

    ends = [chunk for chunk in chunks if isinstance(chunk, TextEndChunk)]
    assert [is_withdrawn(end.provider_metadata) for end in ends] == [True]
