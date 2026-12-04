"""Whether the mock reads a turn's words as off topic, as its arc declares."""

from __future__ import annotations

from strategist.ai.graph.state import PipelineState
from strategist_scripted.models.registry import arc_named
from strategist_scripted.models.turn_arc import earlier_words, standing_directive


def scripted_off_topic(state: PipelineState) -> bool:
    directive = standing_directive(state.user_prompt, earlier_words(state))
    return arc_named(directive.arc).off_topic


__all__ = ["scripted_off_topic"]
