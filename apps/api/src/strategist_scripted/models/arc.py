"""The shape of one arc: whether a message that names it reads as off topic, and
the script the single agent plays."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from pydantic_ai.messages import ModelMessage, TextPart, ToolCallPart

from strategist_scripted.models.single_arcs import single_echo

SingleScript = Callable[[list[ModelMessage]], ToolCallPart | TextPart]


@dataclass(frozen=True)
class Arc:
    off_topic: bool = False
    single: SingleScript = single_echo
