from __future__ import annotations

import re
from dataclasses import dataclass

from strategist.domain.turn_facts import TurnFacts
from strategist.domain.written_links import INLINE_DEST

_AN_ID = r"[^\[\]\s]+"
_A_LINKED_ID = r"[^\[\]()\s]+"
_A_LABEL = r"[^\[\]\n]+"
# Match [record:id] (consuming any inline link destination wrapped around it)
# or [label](record:id), so only the vouched URL (or bare id/label) survives.
A_RECORD = re.compile(
    rf"(?P<gap>[ \t]*)(?:"
    rf"\[record:(?P<record_id>{_AN_ID})\](?:\({INLINE_DEST}\))?"
    rf"|(?<!!)\[(?P<label>{_A_LABEL})\]\(record:(?P<linked_id>{_A_LINKED_ID})\)"
    rf")"
)
_AN_OPEN_DEST = rf"\({INLINE_DEST}(?:\([^()\s]*)?"
_A_RECORD_PREFIX = r"r(?:e(?:c(?:o(?:r(?:d(?::[^\[\]()\s]*)?)?)?)?)?)?"
_AN_OPEN_RECORD = re.compile(
    rf"[ \t]*(?:"
    rf"\[record:{_AN_ID}\](?:{_AN_OPEN_DEST})?"
    rf"|\[(?:r(?:e(?:c(?:o(?:r(?:d(?::[^\[\]\s]*)?)?)?)?)?)?)?"
    rf"|(?<!!)\[{_A_LABEL}(?:\](?:\((?:{_A_RECORD_PREFIX})?)?)?"
    rf")?\Z"
)
_A_RECORD_LINK = re.compile(rf"(?<!!)\[(?P<record_id>{_AN_ID})\]\([^()\s]+\)")
_A_RECORD_ID = re.compile(_AN_ID)


def is_record_id(text: str) -> bool:
    return _A_RECORD_ID.fullmatch(text) is not None


def _typed(match: re.Match[str]) -> str:
    shown = match.group("label") or match.group("record_id")
    return f"{match.group('gap')}{shown}"


def as_typed(text: str) -> str:
    return A_RECORD.sub(_typed, text)


def render_note(note: str, facts: TurnFacts) -> str:
    links = {s.record_id: s.url for s in reversed(facts.citable_records())}

    def linked(match: re.Match[str]) -> str:
        record_id = match.group("record_id") or match.group("linked_id")
        label = match.group("label") or record_id
        url = links.get(record_id)
        shown = label if url is None else f"[{label}]({url})"
        return f"{match.group('gap')}{shown}"

    return A_RECORD.sub(linked, note)


@dataclass
class NoteStream:
    """A note rendered as it is written; a reference and the gap before it are
    held until the reference closes."""

    written: str = ""
    _held: str = ""

    def _prefix(self, text: str) -> str:
        # Preserve a preceding '!' across chunk boundaries so ![alt](record:id)
        # stays an image instead of matching the link branch.
        before = len(self.written) - len(text)
        return "!" if before > 0 and self.written[before - 1] == "!" else ""

    def grow(self, piece: str, facts: TurnFacts) -> str:
        self.written += piece
        text = self._held + piece
        prefix = self._prefix(text)
        window = prefix + text
        open_tail = _AN_OPEN_RECORD.search(window)
        cut = (
            len(text) if open_tail is None else max(open_tail.start() - len(prefix), 0)
        )
        self._held = text[cut:]
        return render_note(prefix + text[:cut], facts)[len(prefix) :]

    def rest(self, facts: TurnFacts) -> str:
        held, self._held = self._held, ""
        prefix = self._prefix(held)
        return render_note(prefix + held, facts)[len(prefix) :]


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
