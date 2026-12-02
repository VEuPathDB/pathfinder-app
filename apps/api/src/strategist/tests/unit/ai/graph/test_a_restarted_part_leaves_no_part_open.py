"""A part whose start arrives again before its end is closed before the new one
opens, so the stream a turn writes leaves no part open."""

from __future__ import annotations

from collections.abc import AsyncIterator, Sequence

from assistant_core.conversation.vercel_adapter import PhaseStreamEmitter
from pydantic_ai.messages import (
    AgentStreamEvent,
    PartDeltaEvent,
    PartEndEvent,
    PartStartEvent,
    TextPart,
    TextPartDelta,
)
from pydantic_ai.ui.vercel_ai.response_types import (
    BaseChunk,
    TextDeltaChunk,
    TextEndChunk,
    TextStartChunk,
)


async def _events(
    events: Sequence[AgentStreamEvent],
) -> AsyncIterator[AgentStreamEvent]:
    for event in events:
        yield event


async def _chunks(events: Sequence[AgentStreamEvent]) -> list[BaseChunk]:
    emitter = PhaseStreamEmitter(message_id="m1")
    return [chunk async for chunk in emitter.chunks(_events(events))]


async def test_a_restarted_text_part_is_ended_before_it_starts_again() -> None:
    chunks = await _chunks(
        [
            PartStartEvent(index=0, part=TextPart("Three ")),
            PartDeltaEvent(index=0, delta=TextPartDelta("kinases")),
            PartStartEvent(index=0, part=TextPart("Two kinases")),
            PartEndEvent(index=0, part=TextPart("Two kinases")),
        ]
    )

    text = [
        (type(chunk).__name__, chunk.id)
        for chunk in chunks
        if isinstance(chunk, TextStartChunk | TextDeltaChunk | TextEndChunk)
    ]
    first, second = (chunk.id for chunk in chunks if isinstance(chunk, TextStartChunk))
    assert first != second
    assert text == [
        ("TextStartChunk", first),
        ("TextDeltaChunk", first),
        ("TextDeltaChunk", first),
        ("TextEndChunk", first),
        ("TextStartChunk", second),
        ("TextDeltaChunk", second),
        ("TextEndChunk", second),
    ]
