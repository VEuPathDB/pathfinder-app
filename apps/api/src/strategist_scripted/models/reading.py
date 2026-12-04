"""The intent the mock reads a turn's words as, the one its arc declares."""

from __future__ import annotations

from strategist.ai.graph.state import PipelineState
from strategist.ai.lead.intent import UserIntent
from strategist_scripted.models.registry import arc_named
from strategist_scripted.models.turn_arc import earlier_words, standing_directive


def scripted_intent(state: PipelineState, words: str) -> UserIntent:
    directive = standing_directive(state.user_prompt, earlier_words(state))
    return arc_named(directive.arc).reading(state, words)


__all__ = ["scripted_intent"]
