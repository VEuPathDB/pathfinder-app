from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class NothingKept:
    tasks: tuple[object, ...] = ()


class KeepsNoStoppedRun:
    async def aget_state(self, config: dict[str, Any]) -> NothingKept:
        del config
        return NothingKept()
