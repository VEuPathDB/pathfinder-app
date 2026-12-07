"""The deterministic test model: role detection and arc routing.

A role is read from the tools an agent offers. The arc is the one the turn's
message names with an ``[[arc:<name>]]`` token, and each role plays that arc's
script.
"""

from __future__ import annotations

from collections.abc import AsyncIterator

from assistant_core.models.scripted import (
    RoleMarkers,
    ScriptedModel,
    current_turn,
    current_user_text,
    scripted_call,
    terminal_call,
    user_texts,
)
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import AgentInfo, DeltaToolCall
from pydantic_ai.profiles import ModelProfile

from strategist.ai.single.check_strategy import JUDGE_VERDICT
from strategist_scripted.models.compaction import compaction, compacts_the_notes
from strategist_scripted.models.directive import ArcDirective
from strategist_scripted.models.measured import MeasuredModel
from strategist_scripted.models.reads import instructions_of
from strategist_scripted.models.reasons import with_reason
from strategist_scripted.models.registry import arc_named
from strategist_scripted.models.turn_arc import standing_directive

_ROLES: tuple[RoleMarkers, ...] = (
    RoleMarkers(role="single", markers=frozenset({"suggest_next_steps"})),
    RoleMarkers(role="explore", markers=frozenset({"propose_readings"})),
)


def turn_directive(messages: list[ModelMessage]) -> ArcDirective:
    return standing_directive(
        current_user_text.get(), user_texts(current_turn(messages))
    )


_EXPLORE_MARK = "**Explore mode**"


def explore_script(messages: list[ModelMessage]) -> ToolCallPart | TextPart:
    return arc_named(turn_directive(messages).arc).explore(messages)


def single_script(messages: list[ModelMessage]) -> ToolCallPart | TextPart:
    return arc_named(turn_directive(messages).arc).single(messages)


def _unmarked(messages: list[ModelMessage]) -> ToolCallPart | TextPart:
    if compacts_the_notes(messages):
        return compaction(messages)
    if _EXPLORE_MARK in instructions_of(messages):
        return explore_script(messages)
    return terminal_call({})


STRATEGIST_SCRIPT = ScriptedModel(
    roles=_ROLES,
    scripts={"explore": explore_script, "single": single_script},
    unknown=_unmarked,
)


def _scripted(messages: list[ModelMessage], info: AgentInfo) -> ToolCallPart | TextPart:
    if any(tool.name == JUDGE_VERDICT for tool in info.output_tools):
        return scripted_call(JUDGE_VERDICT, {"matches_the_request": True})
    return with_reason(STRATEGIST_SCRIPT.response_part(messages, info), info)


def _respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
    return ModelResponse(parts=[_scripted(messages, info)])


_PIECE = 16


def _pieces(text: str) -> list[str]:
    return [text[at : at + _PIECE] for at in range(0, len(text), _PIECE)] or [text]


async def _stream(
    messages: list[ModelMessage], info: AgentInfo
) -> AsyncIterator[str | dict[int, DeltaToolCall]]:
    """The scripted part in pieces, as a provider streams it."""
    match _scripted(messages, info):
        case TextPart(content=text):
            for piece in _pieces(text):
                yield piece
        case call:
            first, *rest = _pieces(call.args_as_json_str())
            yield {
                0: DeltaToolCall(
                    name=call.tool_name, json_args=first, tool_call_id=call.tool_call_id
                )
            }
            for piece in rest:
                yield {0: DeltaToolCall(json_args=piece)}


def get_mock_model() -> MeasuredModel:
    return MeasuredModel(
        _respond,
        _stream,
        model_name=STRATEGIST_SCRIPT.model_name,
        profile=ModelProfile(
            supports_inline_system_prompts=True, supports_json_schema_output=True
        ),
    )


__all__ = ["STRATEGIST_SCRIPT", "get_mock_model", "turn_directive"]
