"""The facts and links parts a turn writes, each under one id, so a later write
replaces the part in place."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4

from assistant_core.graph.emit import emit_chunk

from strategist.ai.graph.stream_events import facts_event, reply_links_event
from strategist.domain.reply_links import ReplyLinks
from strategist.domain.turn_facts import TurnFacts


@dataclass
class FactsParts:
    part_id: str = field(default_factory=lambda: uuid4().hex)
    _facts: TurnFacts | None = None
    _links: ReplyLinks | None = None

    def write(self, writer: Any, facts: TurnFacts, links: ReplyLinks) -> None:
        """Write each part that changed since it was last written; a part that
        was never written and holds nothing stays unwritten."""
        if facts != self._facts and (self._facts is not None or not facts.empty()):
            emit_chunk(writer, facts_event(facts, part_id=f"facts-{self.part_id}"))
            self._facts = facts
        if links != self._links and (self._links is not None or links.links):
            emit_chunk(
                writer, reply_links_event(links, part_id=f"links-{self.part_id}")
            )
            self._links = links


__all__ = ["FactsParts"]
