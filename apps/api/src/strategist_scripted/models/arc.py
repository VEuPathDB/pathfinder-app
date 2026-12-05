"""The shape of one arc: whether a message that names it reads as off topic, and
the script Explore and the single agent play."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from pydantic_ai.messages import ModelMessage, TextPart, ToolCallPart

from strategist_scripted.models.played import asked_questions, played
from strategist_scripted.models.single_arcs import single_echo

ExploreScript = Callable[[list[ModelMessage]], ToolCallPart | TextPart]

EXPLORE_ECHO = (
    "[mock] This answers in Explore mode and proposes no reading. Switch to "
    "Build and I will make it a strategy."
)


def explore_echo(messages: list[ModelMessage]) -> ToolCallPart | TextPart:
    return played([asked_questions()], EXPLORE_ECHO, messages)


@dataclass(frozen=True)
class Arc:
    off_topic: bool = False
    explore: ExploreScript = explore_echo
    single: ExploreScript = single_echo
