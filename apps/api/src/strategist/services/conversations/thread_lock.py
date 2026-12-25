from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from strategist.persistence.lock_engine import (
    HOLD_IDLE_SECONDS,
    HOLD_WAIT_SECONDS,
    advisory_xact_lock,
)

__all__ = [
    "HOLD_IDLE_SECONDS",
    "HOLD_WAIT_SECONDS",
    "hold_thread",
    "try_lock_thread",
]

_TRY_FOR_THE_TRANSACTION = text(
    "SELECT pg_try_advisory_xact_lock(hashtextextended(:key, 0))",
)


def _key(conversation_id: UUID) -> str:
    return f"thread:{conversation_id}"


@asynccontextmanager
async def hold_thread(
    conversation_id: UUID,
    *,
    wait_seconds: float = HOLD_WAIT_SECONDS,
    idle_seconds: float = HOLD_IDLE_SECONDS,
) -> AsyncIterator[None]:
    async with advisory_xact_lock(
        _key(conversation_id),
        wait_seconds=wait_seconds,
        idle_seconds=idle_seconds,
        log_event="the thread lock did not end cleanly; its connection is discarded",
        log_fields={"conversation_id": str(conversation_id)},
    ):
        yield


async def try_lock_thread(session: AsyncSession, conversation_id: UUID) -> bool:
    taken = await session.scalar(
        _TRY_FOR_THE_TRANSACTION,
        {"key": _key(conversation_id)},
    )
    return bool(taken)
