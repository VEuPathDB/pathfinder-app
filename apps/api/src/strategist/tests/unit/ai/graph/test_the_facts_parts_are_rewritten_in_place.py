"""A turn writes its facts and links parts under one id each, writes them again
only when they change, and writes nothing for facts or links that hold nothing."""

from __future__ import annotations

from typing import Any

from strategist.ai.conversation._turn_helpers import _extract_chunk
from strategist.ai.graph._facts_parts import FactsParts
from strategist.domain.reply_links import ReplyLinks
from strategist.domain.turn_facts import StepFact, TurnFacts

_ONE_STEP = TurnFacts(
    steps=[StepFact(step_id="s1", display_name="Signal Peptide", count=479)],
    root_count=479,
)
_TWO_STEPS = TurnFacts(
    steps=[
        StepFact(step_id="s1", display_name="Signal Peptide", count=479),
        StepFact(step_id="s2", display_name="Transmembrane", count=61),
    ],
    root_count=61,
)
_LINKS = ReplyLinks(links=["https://qa.plasmodb.org/plasmo.qa/app/record/gene/PF3D7_1"])


def _written(parts: FactsParts, *writes: tuple[TurnFacts, ReplyLinks]) -> list[Any]:
    payloads: list[object] = []
    for facts, links in writes:
        parts.write(payloads.append, facts, links)
    return [(c["type"], c["id"]) for p in payloads if (c := _extract_chunk(p))]


def test_facts_written_twice_unchanged_are_written_once() -> None:
    parts = FactsParts()

    written = _written(parts, (_ONE_STEP, _LINKS), (_ONE_STEP, _LINKS))

    assert written == [
        ("data-facts", f"facts-{parts.part_id}"),
        ("data-reply-links", f"links-{parts.part_id}"),
    ]


def test_changed_facts_replace_the_part_under_the_same_id() -> None:
    parts = FactsParts()

    written = _written(parts, (_ONE_STEP, ReplyLinks()), (_TWO_STEPS, ReplyLinks()))

    assert written == [("data-facts", f"facts-{parts.part_id}")] * 2


def test_facts_and_links_that_hold_nothing_write_no_part() -> None:
    assert _written(FactsParts(), (TurnFacts(), ReplyLinks())) == []
