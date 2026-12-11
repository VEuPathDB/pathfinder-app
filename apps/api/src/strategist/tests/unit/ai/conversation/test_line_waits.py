from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID, uuid4

from assistant_core.conversation.open_parts import OpenParts
from pydantic_ai.ui.vercel_ai.response_types import (
    BaseChunk,
    ToolInputAvailableChunk,
)

from strategist.ai.conversation.line_waits import LineWaits
from strategist.ai.conversation.tracking_writer import TrackingWriter
from strategist.domain.work_lines import WorkLines
from strategist.platform.running_call import running_call


@dataclass
class _Writer:
    conversation_id: UUID = field(default_factory=uuid4)
    turn_id: UUID = field(default_factory=uuid4)
    chunks: list[dict[str, Any]] = field(default_factory=list)

    async def write(self, chunk: dict[str, Any]) -> int:
        self.chunks.append(chunk)
        return len(self.chunks)


def _wire(chunk: BaseChunk) -> dict[str, Any]:
    return chunk.model_dump(by_alias=True, mode="json", exclude_none=True)


async def _two_running(writer: _Writer) -> TrackingWriter:
    tracked = TrackingWriter(
        inner=writer,
        conversation_id=writer.conversation_id,
        turn_id=writer.turn_id,
        open_parts=OpenParts(),
    )
    for call_id, search in (("call_a", "A"), ("call_b", "B")):
        await tracked.write(
            _wire(
                ToolInputAvailableChunk(
                    tool_call_id=call_id,
                    tool_name="probe_search",
                    input={"searchName": search},
                )
            )
        )
    writer.chunks.clear()
    return tracked


def _waits(chunk: dict[str, Any]) -> list[tuple[list[str], str | None]]:
    lines = WorkLines.model_validate(chunk["data"]).lines
    return [(line.call_ids, line.waiting) for line in lines]


async def test_only_the_line_of_the_call_that_waits_carries_the_wait() -> None:
    writer = _Writer()
    waits = LineWaits(writer=await _two_running(writer))

    with running_call("call_a"):
        await waits.waiting("plasmodb")
    waiting = writer.chunks[-1]
    with running_call("call_a"):
        await waits.running("plasmodb")

    assert (
        [chunk["type"] for chunk in writer.chunks],
        _waits(waiting),
        _waits(writer.chunks[-1]),
    ) == (
        ["data-work-lines", "data-work-lines"],
        [(["call_a"], "Waiting for PlasmoDB"), (["call_b"], None)],
        [(["call_a"], None), (["call_b"], None)],
    )


async def test_a_wait_outside_any_call_shows_on_the_status_line() -> None:
    writer = _Writer()
    waits = LineWaits(writer=await _two_running(writer))

    await waits.waiting("plasmodb")
    await waits.running("plasmodb")

    assert [(c["type"], c["data"]["label"]) for c in writer.chunks] == [
        ("data-turn-status", "Waiting for PlasmoDB"),
        ("data-turn-status", ""),
    ]
