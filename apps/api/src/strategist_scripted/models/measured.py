from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Any, Final

from assistant_core.conversation.history import history_tokens, is_summary_request
from pydantic_ai import RunContext
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart
from pydantic_ai.models import ModelRequestParameters, StreamedResponse
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, FunctionModel
from pydantic_ai.profiles import ModelProfile
from pydantic_ai.settings import ModelSettings
from pydantic_ai.usage import RequestUsage

SCRIPTED_SUMMARY: Final = "The earlier turns of this conversation, summarized."

type ScriptedStream = AsyncIterator[str | dict[int, DeltaToolCall]]
type Respond = Callable[[list[ModelMessage], AgentInfo], ModelResponse]
type Stream = Callable[[list[ModelMessage], AgentInfo], ScriptedStream]


class MeasuredModel(FunctionModel):
    def __init__(
        self,
        respond: Respond,
        stream: Stream,
        *,
        model_name: str,
        profile: ModelProfile | None = None,
    ) -> None:
        def _respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
            if is_summary_request(info.instructions):
                return ModelResponse(parts=[TextPart(SCRIPTED_SUMMARY)])
            return respond(messages, info)

        async def _stream(
            messages: list[ModelMessage], info: AgentInfo
        ) -> ScriptedStream:
            if is_summary_request(info.instructions):
                yield SCRIPTED_SUMMARY
                return
            async for piece in stream(messages, info):
                yield piece

        super().__init__(
            _respond, stream_function=_stream, model_name=model_name, profile=profile
        )

    @asynccontextmanager
    async def request_stream(
        self,
        messages: list[ModelMessage],
        model_settings: ModelSettings | None,
        model_request_parameters: ModelRequestParameters,
        run_context: RunContext[Any] | None = None,
    ) -> AsyncIterator[StreamedResponse]:
        async with super().request_stream(
            messages, model_settings, model_request_parameters, run_context
        ) as streamed:
            streamed.usage.incr(RequestUsage(input_tokens=history_tokens(messages)))
            yield streamed


__all__ = ["SCRIPTED_SUMMARY", "MeasuredModel"]
