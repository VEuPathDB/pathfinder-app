"""The answer every Lead arc ends on, and the words it writes there."""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Literal

from assistant_core.models.scripted import terminal_call
from pydantic_ai.messages import ToolCallPart

from strategist_scripted.models.numbers import written_numbers

LeadTurnState = Literal["await_user", "complete"]

_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


def lead_final(
    prose: str,
    next_state: LeadTurnState,
    *,
    questions: Sequence[str] = (),
) -> ToolCallPart:
    """The Lead's final answer, as the turn contract reads it: any question the
    arc asks, then what it wrote, in the order the answer's schema names them."""
    asked = [{"question": question} for question in questions]
    return terminal_call(
        {
            "nextState": next_state,
            **({"askedQuestions": asked} if asked else {}),
            "prose": prose,
        },
    )


def narrated(text: str) -> str:
    """The sentences of ``text`` that write no number, which only the facts
    beside a note state."""
    sentences = _SENTENCE_END.split(text.strip())
    return " ".join(s for s in sentences if s and not written_numbers(s))


def spoken(text: str) -> str:
    """``text`` with each number taken out."""
    for number in written_numbers(text):
        text = re.sub(rf"(?<![\w.,]){re.escape(number)}(?![\w%]|[.,]\d)", "", text)
    return " ".join(text.split())
