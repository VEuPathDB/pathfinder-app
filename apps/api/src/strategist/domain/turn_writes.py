from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID


@dataclass
class TurnWrites:
    conversation_id: UUID
    message_id: UUID
    site_written: bool = False


__all__ = ["TurnWrites"]
