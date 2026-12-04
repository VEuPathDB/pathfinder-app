"""The shape of one arc: how the turn's words read when a message names it, and
the script Explore and the single agent play."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from assistant_core.models.scripted import scripted_text
from pydantic_ai.messages import ModelMessage, TextPart, ToolCallPart

from strategist.ai.graph.state import PipelineState
from strategist.ai.lead.intent import UserIntent
from strategist_scripted.models.single_arcs import single_echo

ExploreScript = Callable[[list[ModelMessage]], ToolCallPart | TextPart]
Reading = Callable[[PipelineState, str], UserIntent]

EXPLORE_ECHO = (
    "[mock] This answers in Explore mode and proposes no reading. Switch to "
    "Build and I will make it a strategy."
)


def explore_echo(messages: list[ModelMessage]) -> TextPart:
    del messages
    return scripted_text(EXPLORE_ECHO)


@dataclass(frozen=True)
class Arc:
    reading: Reading
    explore: ExploreScript = explore_echo
    single: ExploreScript = single_echo
