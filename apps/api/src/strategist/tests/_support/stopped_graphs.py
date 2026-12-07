from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class NothingKept:
    tasks: tuple[object, ...] = ()
    values: dict[str, Any] = field(default_factory=dict)


class KeepsNoStoppedRun:
    async def aget_state(self, config: dict[str, Any]) -> NothingKept:
        del config
        return NothingKept()

    async def aget_state_history(
        self, config: dict[str, Any]
    ) -> AsyncIterator[NothingKept]:
        del config
        kept: tuple[NothingKept, ...] = ()
        for snapshot in kept:
            yield snapshot

    async def aupdate_state(
        self, config: dict[str, Any], values: dict[str, Any], as_node: str | None
    ) -> None:
        del config, values, as_node
