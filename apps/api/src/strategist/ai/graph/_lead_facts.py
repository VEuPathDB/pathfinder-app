"""The facts part a turn writes before the first reply it shows, and which
every reply of the turn is rendered from."""

from __future__ import annotations

from typing import Any

from strategist.ai.graph._lead_capture import LeadRunCapture
from strategist.ai.graph._lead_stops import shown_refusal
from strategist.ai.lead.deps import LeadDeps
from strategist.ai.lead.turn_facts import turn_facts
from strategist.domain.reply_links import reply_links
from strategist.domain.turn_facts import TurnFacts


def _facts_now(deps: LeadDeps, capture: LeadRunCapture, *, settled: bool) -> TurnFacts:
    refusal = shown_refusal(capture.run_error)
    return turn_facts(deps, refusal=refusal, settled=settled)


def _write(
    writer: Any, deps: LeadDeps, capture: LeadRunCapture, facts: TurnFacts
) -> None:
    markers = deps.state.turn_markers
    links = reply_links(facts, markers.retrieved_sources, markers.route_links)
    capture.facts_parts.write(writer, facts, links)


def show_the_facts(writer: Any, deps: LeadDeps, capture: LeadRunCapture) -> TurnFacts:
    """Settle the turn's facts once, record what they show, and write each part
    that changed since a streamed reply wrote it."""
    if capture.facts_shown:
        return capture.facts
    capture.facts_shown = True
    capture.facts = _facts_now(deps, capture, settled=True)
    deps.state.domain.record_shown(capture.facts.shown_records())
    _write(writer, deps, capture, capture.facts)
    return capture.facts


def preview_the_facts(
    writer: Any, deps: LeadDeps, capture: LeadRunCapture
) -> TurnFacts:
    """The facts a reply streamed now is rendered from, written before it."""
    if capture.facts_shown:
        return capture.facts
    facts = _facts_now(deps, capture, settled=False)
    _write(writer, deps, capture, facts)
    return facts
