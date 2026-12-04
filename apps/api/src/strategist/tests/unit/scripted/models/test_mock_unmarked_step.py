"""A step whose agent offers no tool plays the Explore arc only in Explore's run."""

from __future__ import annotations

import contextvars

from pydantic import TypeAdapter
from pydantic_ai.messages import ModelRequest, TextPart, ToolCallPart, UserPromptPart
from pydantic_ai.models import ModelRequestParameters
from pydantic_ai.models.function import AgentInfo

from strategist.ai.explore._explore_instructions import EXPLORE_INSTRUCTIONS
from strategist.ai.lead.scripted_scope import bind_scripted_scope
from strategist_scripted.models import STRATEGIST_SCRIPT
from strategist_scripted.models.prose_arcs import OFF_TOPIC_PROSE

_TEXT = "Write me a poem [[arc:off-topic]]"
_NO_TOOLS = AgentInfo(
    function_tools=[],
    allow_text_output=True,
    output_tools=[],
    model_settings=None,
    model_request_parameters=ModelRequestParameters(),
    instructions=None,
)


def _answer(instructions: str) -> TextPart | ToolCallPart:
    def run() -> TextPart | ToolCallPart:
        bind_scripted_scope("plasmodb", _TEXT)
        request = ModelRequest(
            parts=[UserPromptPart(content=_TEXT)], instructions=instructions
        )
        return STRATEGIST_SCRIPT.response_part([request], _NO_TOOLS)

    return contextvars.copy_context().run(run)


def test_explores_step_with_no_tool_answers_from_its_arc() -> None:
    assert _answer(EXPLORE_INSTRUCTIONS) == TextPart(content=OFF_TOPIC_PROSE)


def test_another_agents_step_with_no_tool_ends_empty() -> None:
    answer = TypeAdapter(ToolCallPart).validate_python(_answer("Write a short title."))

    assert answer.args_as_dict() == {}
