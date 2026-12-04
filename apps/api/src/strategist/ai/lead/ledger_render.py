"""The full detail of one ledger section, rendered for the Lead to read."""

from __future__ import annotations

from collections.abc import Sequence

from assistant_core.graph.tool_summary import count_noun

from strategist.domain.strategy.operational_spec import (
    OpenSlot,
)
from strategist.domain.strategy.question_options import OptionBinding, SetValues
from strategist.domain.strategy.questions import OpenQuestion
from strategist.domain.strategy.readings import ReadValues

# The most values one question card offers.
_OPTION_WINDOW = 8


def _asked(slot: OpenSlot, questions: Sequence[OpenQuestion]) -> str:
    """The slot's question and the values its card offers: the recorded card's,
    else a vocabulary that fits a card, else how many values it holds."""
    carded = [
        option.label
        for question in questions
        for option in question.options
        if _sets(option.binding, slot)
    ]
    if carded:
        return f"{slot.question}; card: {' | '.join(carded)}"
    if not slot.options:
        return slot.question
    if len(slot.options) > _OPTION_WINDOW:
        return f"{slot.question}; {count_noun(len(slot.options), 'value')}"
    return f"{slot.question}; options: {' | '.join(slot.options)}"


def _sets(binding: OptionBinding, slot: OpenSlot) -> bool:
    match binding:
        case (
            SetValues(criterion_id=criterion_id, params=params)
            | ReadValues(criterion_id=criterion_id, params=params)
        ):
            return criterion_id == slot.criterion_id and slot.param_name in params
        case _:
            return False
