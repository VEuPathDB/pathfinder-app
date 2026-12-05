"""A reply shown while the model writes it: closed as the reply when the run
accepts it, and marked withdrawn when the run discards it."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Protocol
from uuid import uuid4

from pydantic_ai.ui.vercel_ai.response_types import (
    AbortChunk,
    BaseChunk,
    ErrorChunk,
    FinishStepChunk,
    MessageMetadataChunk,
    StartStepChunk,
    TextDeltaChunk,
    TextEndChunk,
    TextStartChunk,
    ToolInputStartChunk,
)

from strategist.ai.graph._lead_card_hold import CardHold
from strategist.domain.reply_note import NoteStream
from strategist.domain.turn_facts import TurnFacts
from strategist.domain.withdrawn_text import withdrawn_metadata


@dataclass
class _Draft:
    text_id: str
    facts: TurnFacts
    note: NoteStream = field(default_factory=NoteStream)

    def grow(self, piece: str) -> list[BaseChunk]:
        shown = self.note.grow(piece, self.facts)
        return [TextDeltaChunk(id=self.text_id, delta=shown)] if shown else []

    def end(self, *, withdrawn: bool) -> list[BaseChunk]:
        rest = self.note.rest(self.facts)
        mark = withdrawn_metadata(None) if withdrawn else None
        return [
            *([TextDeltaChunk(id=self.text_id, delta=rest)] if rest else []),
            TextEndChunk(id=self.text_id, provider_metadata=mark),
        ]


@dataclass
class ReplyStream:
    """The text part a run streams its reply into. ``show_facts`` writes the
    facts the draft is rendered from, before its first word."""

    show_facts: Callable[[], TurnFacts]
    name: str
    shown: str | None = None
    _draft: _Draft | None = None

    @property
    def written(self) -> str:
        return "" if self._draft is None else self._draft.note.written

    def grow(self, piece: str) -> list[BaseChunk]:
        if not piece:
            return []
        if self._draft is None:
            text_id = f"{self.name}-{uuid4().hex}"
            self._draft = _Draft(text_id=text_id, facts=self.show_facts())
            return [TextStartChunk(id=text_id), *self._draft.grow(piece)]
        return self._draft.grow(piece)

    def settle(self, accepted: str | None) -> list[BaseChunk]:
        """Close the draft as the reply when it begins the accepted text, and
        as withdrawn otherwise."""
        draft, self._draft = self._draft, None
        if draft is None:
            return []
        self.shown = None
        written = draft.note.written
        if accepted is None or not accepted.startswith(written):
            return draft.end(withdrawn=True)
        self.shown = accepted
        return [*draft.grow(accepted[len(written) :]), *draft.end(withdrawn=False)]


class ReplyGate(Protocol):
    def admit(self, chunk: BaseChunk) -> list[BaseChunk]: ...


@dataclass
class ExploreReplyGate:
    """The model's own text, shown as the reply it may become. ``accepted`` is
    the text the run answered with, read when its result arrives."""

    reply: ReplyStream
    accepted: Callable[[], str | None]
    held: Callable[[], bool]

    def admit(self, chunk: BaseChunk) -> list[BaseChunk]:
        match chunk:
            case TextDeltaChunk(delta=delta):
                return [] if self.held() else self.reply.grow(delta)
            case TextStartChunk():
                return self.reply.settle(None)
            case TextEndChunk():
                return []
            case MessageMetadataChunk():
                return [*self.reply.settle(self.accepted()), chunk]
            case (
                ToolInputStartChunk()
                | StartStepChunk()
                | FinishStepChunk()
                | ErrorChunk()
                | AbortChunk()
            ):
                return [*self.reply.settle(None), chunk]
            case _:
                return [chunk]


def admitted(gate: ReplyGate, hold: CardHold, chunk: BaseChunk) -> list[BaseChunk]:
    """The chunks to write now: the reply's own, then the calls no card holds."""
    return [kept for passed in gate.admit(chunk) for kept in hold.admit(passed)]


__all__ = [
    "ExploreReplyGate",
    "ReplyGate",
    "ReplyStream",
    "admitted",
]
