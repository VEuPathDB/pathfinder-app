from __future__ import annotations

import re
from dataclasses import dataclass

from strategist.domain.turn_facts import TurnFacts
from strategist.domain.written_links import INLINE_DEST

_AN_ID = r"[^\[\]\s]+"
# Also consume an inline link destination when a model wraps [record:id] in
# Markdown link syntax, so only the vouched URL (or bare id) survives.
A_RECORD = re.compile(
    rf"(?P<gap>[ \t]*)\[record:(?P<record_id>{_AN_ID})\](?:\({INLINE_DEST}\))?"
)
_AN_OPEN_DEST = rf"\({INLINE_DEST}(?:\([^()\s]*)?"
_AN_OPEN_RECORD = re.compile(
    rf"[ \t]*(?:\[record:{_AN_ID}\](?:{_AN_OPEN_DEST})?|"
    r"\[(?:r(?:e(?:c(?:o(?:r(?:d(?::[^\[\]\s]*)?)?)?)?)?)?)?)?\Z"
)
_A_RECORD_LINK = re.compile(rf"(?<!!)\[(?P<record_id>{_AN_ID})\]\([^()\s]+\)")
_A_RECORD_ID = re.compile(_AN_ID)


def is_record_id(text: str) -> bool:
    return _A_RECORD_ID.fullmatch(text) is not None


def as_typed(text: str) -> str:
    return A_RECORD.sub(r"\g<gap>\g<record_id>", text)


def render_note(note: str, facts: TurnFacts) -> str:
    links = {s.record_id: s.url for s in reversed(facts.citable_records())}

    def linked(match: re.Match[str]) -> str:
        record_id = match.group("record_id")
        url = links.get(record_id)
        shown = record_id if url is None else f"[{record_id}]({url})"
        return f"{match.group('gap')}{shown}"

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
    "as_typed",
    "is_record_id",
    "linked_records",
    "render_note",
]
