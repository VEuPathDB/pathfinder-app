"""The scripted model streams its text and its call arguments in pieces, so a
reader of the stream sees a reply grow."""

from __future__ import annotations

import json

from pydantic import TypeAdapter
from pydantic_ai.messages import ModelMessage, ModelRequest, UserPromptPart
from pydantic_ai.models import ModelRequestParameters
from pydantic_ai.models.function import AgentInfo, DeltaToolCall
from pydantic_ai.tools import ToolDefinition

from strategist.ai.lead.scripted_scope import bind_scripted_scope
from strategist_scripted.models import get_mock_model
from strategist_scripted.models.single_arcs import OFF_TOPIC_PROSE

_CALLS = TypeAdapter(dict[int, DeltaToolCall])


def _single_info() -> AgentInfo:
    return AgentInfo(
        function_tools=[ToolDefinition(name="suggest_next_steps")],
        allow_text_output=True,
        output_tools=[],
        model_settings=None,
        model_request_parameters=ModelRequestParameters(),
        instructions=None,
    )


def _asked(text: str) -> list[ModelMessage]:
    return [ModelRequest(parts=[UserPromptPart(content=text)])]


async def _streamed(text: str) -> list[object]:
    bind_scripted_scope("plasmodb", text)
    stream = get_mock_model().stream_function
    assert stream is not None
    return [piece async for piece in stream(_asked(text), _single_info())]


async def test_a_text_reply_arrives_in_several_pieces() -> None:
    pieces = await _streamed("Write me a poem. [[arc:off-topic]]")

    texts = [piece for piece in pieces if isinstance(piece, str)]
    assert (len(texts) > 1, "".join(texts)) == (True, OFF_TOPIC_PROSE)


async def test_a_call_names_itself_first_and_streams_its_arguments() -> None:
    pieces = [
        _CALLS.validate_python(piece)[0]
        for piece in await _streamed("Which genes? [[arc:single-build]]")
    ]

    first, *rest = pieces
    args = json.loads("".join(piece.json_args or "" for piece in pieces))
    assert (first.name, len(rest) > 0, [p.name for p in rest]) == (
        "build_strategy",
        True,
        [None] * len(rest),
    )
    assert "root" in args
