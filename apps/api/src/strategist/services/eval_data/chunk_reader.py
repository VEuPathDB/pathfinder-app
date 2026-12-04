"""Reading requests, the facts each turn showed and replies out of the chunk
log.

The chunk log is the durable record of what the user saw, so it is what an
extract is made of. Every text that leaves here is redacted first.
"""

from __future__ import annotations

from collections.abc import Sequence

from assistant_core.conversation.ui_message_reducer import USER_MESSAGE_CHUNK_TYPE
from assistant_core.platform.pydantic_base import CamelModel
from pydantic import BaseModel, ConfigDict, Field, JsonValue

from strategist.domain.turn_facts import TurnFacts
from strategist.domain.withdrawn_text import ShownText
from strategist.domain.written_links import unescaped_markdown
from strategist.evals.extract import ExtractedTurn
from strategist.evals.redaction import redact_text

_TEXT_KINDS = frozenset({"text-start", "text-delta", "text-end"})
FACTS = "data-facts"
TURN_WITHDRAWN = "data-turn-withdrawn"


class WithdrawnPrompt(CamelModel):
    model_config = ConfigDict(extra="ignore")

    message_id: str


class ChunkPart(CamelModel):
    model_config = ConfigDict(extra="ignore")

    type: str = ""
    text: str = ""


class ChunkMessage(CamelModel):
    model_config = ConfigDict(extra="ignore")

    id: str = ""
    role: str = ""
    parts: list[ChunkPart] = Field(default_factory=list)

    def text(self) -> str:
        return "".join(part.text for part in self.parts if part.type == "text")


class ConversationChunk(CamelModel):
    """One logged chunk, read for the four things an extract needs."""

    model_config = ConfigDict(extra="ignore")

    type: str = ""
    id: str | None = None
    delta: str = ""
    provider_metadata: dict[str, dict[str, JsonValue]] | None = None
    message: ChunkMessage | None = None
    data: dict[str, JsonValue] | None = None


class LoggedChunk(BaseModel):
    """One ``conversation_events`` row, as extraction reads it."""

    model_config = ConfigDict(frozen=True, from_attributes=True, extra="ignore")

    chunk: ConversationChunk


def read_turns(rows: Sequence[LoggedChunk]) -> list[ExtractedTurn]:
    """The exchanges in the log, in order, redacted.

    A user message opens a turn; the text parts that follow, less any the turn
    withdrew, are its reply, and the last facts part that follows is what it
    showed beside the reply. One id
    names one message, so a repeated envelope keeps the first. A prompt the
    thread withdrew is no turn.
    """
    ids: list[str] = []
    requests: list[str] = []
    replies: list[ShownText] = []
    shown: list[TurnFacts | None] = []
    withdrawn: set[str] = set()
    for row in rows:
        chunk = row.chunk
        if chunk.type == USER_MESSAGE_CHUNK_TYPE and chunk.message is not None:
            message = chunk.message
            if message.role != "user" or (message.id and message.id in ids):
                continue
            ids.append(message.id)
            requests.append(redact_text(message.text()))
            replies.append(ShownText())
            shown.append(None)
        elif chunk.type in _TEXT_KINDS and replies:
            replies[-1].read(
                chunk.type, chunk.id or "", chunk.delta, chunk.provider_metadata
            )
        elif chunk.type == FACTS and chunk.data is not None and shown:
            shown[-1] = TurnFacts.model_validate(chunk.data).redacted(redact_text)
        elif chunk.type == TURN_WITHDRAWN and chunk.data is not None:
            withdrawn.add(WithdrawnPrompt.model_validate(chunk.data).message_id)
    return [
        ExtractedTurn(
            request=request,
            reply=redact_text(unescaped_markdown(reply.text())),
            facts=facts,
        )
        for message_id, request, reply, facts in zip(
            ids, requests, replies, shown, strict=True
        )
        if message_id not in withdrawn
    ]


__all__ = ["LoggedChunk", "read_turns"]
