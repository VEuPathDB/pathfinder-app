from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from assistant_core.conversation.event_writer import ChatWriter
from assistant_core.conversation.open_parts import OpenParts

from strategist.ai.conversation.work_log import WorkLog


@dataclass
class TrackingWriter:
    """Writes through and remembers which parts are still open."""

    inner: ChatWriter
    conversation_id: UUID
    turn_id: UUID
    open_parts: OpenParts
    work: WorkLog = field(default_factory=WorkLog)
    lines_in_order: asyncio.Lock = field(default_factory=asyncio.Lock)

    async def write(self, chunk: dict[str, Any]) -> int:
        self.open_parts.observe(chunk)
        written = await self.inner.write(chunk)
        async with self.lines_in_order:
            for line in self.work.saw(chunk):
                written = await self.inner.write(line)
        return written

    async def call_waits(self, call_id: str, wait: str | None) -> bool:
        if not self.work.holds(call_id):
            return False
        async with self.lines_in_order:
            for line in self.work.waits(call_id, wait):
                await self.inner.write(line)
        return True


__all__ = ["TrackingWriter"]
