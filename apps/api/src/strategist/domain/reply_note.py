from __future__ import annotations

import re
from dataclasses import dataclass

from strategist.domain.turn_facts import TurnFacts

A_RECORD = re.compile(r"(?P<gap>[ \t]*)\[record:(?P<record_id>[^\[\]\s]+)\]")
_AN_OPEN_RECORD = re.compile(r"[ \t]*(\[(r(e(c(o(r(d(:[^\[\]\s]*)?)?)?)?)?)?)?)?\Z")
_A_RECORD_LINK = re.compile(r"(?<!!)\[(?P<record_id>[^\[\]\s]+)\]\([^()\s]+\)")


def render_note(note: str, facts: TurnFacts) -> str:
    links = {s.record_id: s.url for s in reversed(facts.citable_records())}

    def linked(match: re.Match[str]) -> str:
        url = links.get(match.group("record_id"))
        if url is None:
            return ""
        return f"{match.group('gap')}[{match.group('record_id')}]({url})"

    return A_RECORD.sub(linked, note)


@dataclass
class NoteStream:
    """A note rendered as it is written; a reference and the gap before it are
    held until the reference closes."""

    written: str = ""
    _held: str = ""

    def grow(self, piece: str, facts: TurnFacts) -> str:
        self.written += piece
        text = self._held + piece
        cut = (
            len(text)
            if (open_tail := _AN_OPEN_RECORD.search(text)) is None
            else open_tail.start()
        )
        self._held = text[cut:]
        return render_note(text[:cut], facts)

    def rest(self, facts: TurnFacts) -> str:
        held, self._held = self._held, ""
        return render_note(held, facts)


def linked_records(rendered: str) -> list[str]:
    found = (m.group("record_id") for m in _A_RECORD_LINK.finditer(rendered))
    return list(dict.fromkeys(found))


__all__ = [
    "A_RECORD",
    "NoteStream",
    "linked_records",
    "render_note",
]
