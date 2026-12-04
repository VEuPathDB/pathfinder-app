from __future__ import annotations

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from strategist.domain.modes import KeptThreadMode, ThreadMode
from strategist.persistence.repositories import (
    read_thread_mode_row,
    write_thread_mode_row,
)
from strategist.platform.config import get_settings


async def open_thread_mode(session: AsyncSession, *, conversation_id: UUID) -> None:
    await write_thread_mode_row(
        session,
        conversation_id=conversation_id,
        kept=KeptThreadMode(build_agent=get_settings().build_agent),
    )


async def keep_thread_mode(
    session: AsyncSession, *, conversation_id: UUID, mode: ThreadMode
) -> None:
    await write_thread_mode_row(
        session, conversation_id=conversation_id, kept=KeptThreadMode(mode=mode)
    )


async def thread_mode_of(
    session: AsyncSession, conversation_id: UUID
) -> KeptThreadMode:
    kept = await read_thread_mode_row(session, conversation_id=conversation_id)
    return KeptThreadMode() if kept is None else kept


async def copy_thread_mode(
    session: AsyncSession, *, source_conversation_id: UUID, target_conversation_id: UUID
) -> None:
    kept = await read_thread_mode_row(session, conversation_id=source_conversation_id)
    if kept is not None:
        await write_thread_mode_row(
            session, conversation_id=target_conversation_id, kept=kept
        )
