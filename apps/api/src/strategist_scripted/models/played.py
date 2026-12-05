from __future__ import annotations

from typing import Final

from assistant_core.models.scripted import (
    called_tool_parts,
    current_turn,
    scripted_call,
    scripted_text,
)
from pydantic_ai.messages import ModelMessage, TextPart, ToolCallPart

FOLLOW_UP_QUESTION: Final = "Which of these genes are expressed in blood stages?"


def asked_questions() -> ToolCallPart:
    return scripted_call("suggest_questions", {"questions": [FOLLOW_UP_QUESTION]})


def played(
    sequence: list[ToolCallPart], reply: str, messages: list[ModelMessage]
) -> ToolCallPart | TextPart:
    made = {call.tool_name for call in called_tool_parts(current_turn(messages))}
    unmade = [call for call in sequence if call.tool_name not in made]
    return unmade[0] if unmade else scripted_text(reply)
