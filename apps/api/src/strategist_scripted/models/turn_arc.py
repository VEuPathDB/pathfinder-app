"""The arc a turn plays, for the reading of its words and for each script alike."""

from __future__ import annotations

from collections.abc import Sequence

from strategist.ai.graph.state import PipelineState
from strategist_scripted.models.directive import ECHO, ArcDirective, directive_of


def standing_directive(said: str, earlier: Sequence[str]) -> ArcDirective:
    directive = directive_of(said)
    if directive.arc != ECHO:
        return directive
    named = (directive_of(text) for text in reversed(earlier))
    return next((found for found in named if found.arc != ECHO), directive)


def earlier_words(state: PipelineState) -> list[str]:
    domain = state.domain
    said = [exchange.said for exchange in domain.exchanges]
    return [domain.original_request, *domain.request_messages, *said]
