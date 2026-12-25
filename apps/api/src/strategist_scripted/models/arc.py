"""The shape of one arc: the script the single agent plays."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from pydantic_ai.messages import ModelMessage, TextPart, ToolCallPart

from strategist_scripted.models.single_arcs import single_echo

SingleScript = Callable[[list[ModelMessage]], ToolCallPart | TextPart]


@dataclass(frozen=True)
class Arc:
    single: SingleScript = single_echo
