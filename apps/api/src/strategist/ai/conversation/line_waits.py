from __future__ import annotations

from dataclasses import dataclass

from strategist.ai.conversation.tracking_writer import TrackingWriter
from strategist.platform.running_call import running_call_id
from strategist.services.search_waits import TurnStatusWaits, waiting_for


@dataclass
class LineWaits:
    writer: TrackingWriter

    async def _tell(self, wait: str | None) -> bool:
        call_id = running_call_id()
        return call_id is not None and await self.writer.call_waits(call_id, wait)

    async def waiting(self, site_id: str) -> None:
        if not await self._tell(waiting_for(site_id)):
            await TurnStatusWaits(self.writer).waiting(site_id)

    async def running(self, site_id: str) -> None:
        if not await self._tell(None):
            await TurnStatusWaits(self.writer).running(site_id)


__all__ = ["LineWaits"]
