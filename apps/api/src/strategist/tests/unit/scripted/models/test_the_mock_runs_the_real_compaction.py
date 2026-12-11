from __future__ import annotations

from collections.abc import AsyncIterator

from assistant_core.conversation.history import context_compaction, history_tokens
from pydantic_ai import Agent
from pydantic_ai.messages import (
    CompactionPart,
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models import ModelRequestParameters
from pydantic_ai.models.function import AgentInfo, DeltaToolCall
from pydantic_ai.tools import ToolDefinition

from strategist.ai.lead.scripted_scope import bind_scripted_scope
from strategist_scripted.models import get_mock_model
from strategist_scripted.models.measured import SCRIPTED_SUMMARY, MeasuredModel

_OVERVIEW = "get_search_overview"


def _history(pairs: int) -> list[ModelMessage]:
    history: list[ModelMessage] = [
        ModelRequest(parts=[UserPromptPart(content="rank the candidates")])
    ]
    for n in range(pairs):
        call = ToolCallPart(_OVERVIEW, {"search_name": f"S{n}"}, f"c{n}")
        history += [
            ModelResponse(parts=[call]),
            ModelRequest(
                parts=[
                    ToolReturnPart(
                        tool_name=_OVERVIEW,
                        content=" ".join(f"s{n}w{i}" for i in range(800)),
                        tool_call_id=call.tool_call_id,
                    )
                ]
            ),
        ]
    return [*history, ModelResponse(parts=[TextPart("read them")])]


async def test_a_streamed_reply_reports_the_input_it_was_sent() -> None:
    history = _history(6)
    bind_scripted_scope("plasmodb", "Which genes? [[arc:single-build]]")
    offered = ModelRequestParameters(
        function_tools=[ToolDefinition(name="suggest_next_steps")]
    )

    async with get_mock_model().request_stream(history, None, offered) as streamed:
        async for _ in streamed:
            pass

    assert streamed.usage.input_tokens >= history_tokens(history)


def _answered(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
    del messages, info
    return ModelResponse(parts=[TextPart("done")])


async def _streamed(
    messages: list[ModelMessage], info: AgentInfo
) -> AsyncIterator[str | dict[int, DeltaToolCall]]:
    del messages, info
    yield "done"


async def test_a_summary_request_gets_the_scripted_summary() -> None:
    model = MeasuredModel(_answered, _streamed, model_name="scripted")
    agent: Agent[None, str] = Agent(
        model,
        capabilities=[
            context_compaction(
                target_tokens=10_000, reference_tools=frozenset({_OVERVIEW})
            )
        ],
    )

    result = await agent.run("continue", message_history=_history(12))

    summaries = [
        part.content
        for message in result.all_messages()
        if isinstance(message, ModelRequest)
        for part in message.parts
        if isinstance(part, CompactionPart)
    ]
    assert (result.output, len(summaries)) == ("done", 1)
    assert SCRIPTED_SUMMARY in (summaries[0] or "")
