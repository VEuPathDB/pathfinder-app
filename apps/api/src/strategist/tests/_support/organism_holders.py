from __future__ import annotations

from collections.abc import Mapping, Sequence
from unittest.mock import AsyncMock

from veupathdb_mcp.catalog import OrganismHolders


def held_by_name(answers: Mapping[str, OrganismHolders]) -> AsyncMock:
    async def _held(
        names: Sequence[str], *, budget_seconds: float
    ) -> dict[str, OrganismHolders]:
        del budget_seconds
        return {name: answers[name] for name in names}

    return AsyncMock(side_effect=_held)


def held_as(answer: OrganismHolders) -> AsyncMock:
    async def _held(
        names: Sequence[str], *, budget_seconds: float
    ) -> dict[str, OrganismHolders]:
        del budget_seconds
        return dict.fromkeys(names, answer)

    return AsyncMock(side_effect=_held)
