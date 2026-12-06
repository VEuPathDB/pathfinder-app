from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID, uuid4

from assistant_core.conversation.open_parts import OpenParts
from pydantic_ai.ui.vercel_ai.response_types import BaseChunk, ToolInputAvailableChunk

from strategist.ai.conversation.line_waits import LineWaits
from strategist.ai.conversation.tracking_writer import TrackingWriter
from strategist.domain.work_lines import WorkLines
from strategist.platform.running_call import running_call


@dataclass
class _SlowLines:
    conversation_id: UUID = field(default_factory=uuid4)
    turn_id: UUID = field(default_factory=uuid4)
    chunks: list[dict[str, Any]] = field(default_factory=list)
    slow: bool = False

    async def write(self, chunk: dict[str, Any]) -> int:
        if self.slow and chunk["type"] == "data-work-lines":
            self.slow = False
            await asyncio.sleep(0.05)
        self.chunks.append(chunk)
        return len(self.chunks)


def _called(call_id: str) -> dict[str, Any]:
    chunk: BaseChunk = ToolInputAvailableChunk(
        tool_call_id=call_id, tool_name="count_search", input={"searchName": call_id}
    )
    return chunk.model_dump(by_alias=True, mode="json", exclude_none=True)


async def test_a_wait_written_while_older_lines_are_in_flight_lands_last() -> None:
    inner = _SlowLines()
    tracked = TrackingWriter(
        inner=inner,
        conversation_id=inner.conversation_id,
        turn_id=inner.turn_id,
        open_parts=OpenParts(),
    )
    await tracked.write(_called("call_a"))
    inner.slow = True

    older = asyncio.create_task(tracked.write(_called("call_b")))
    await asyncio.sleep(0)
    with running_call("call_a"):
        await LineWaits(writer=tracked).waiting("plasmodb")
    await older

    last = [c for c in inner.chunks if c["type"] == "data-work-lines"][-1]
    assert [
        (line.call_ids, line.waiting)
        for line in WorkLines.model_validate(last["data"]).lines
    ] == [(["call_a"], "Waiting for PlasmoDB"), (["call_b"], None)]
