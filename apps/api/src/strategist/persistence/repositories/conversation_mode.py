from __future__ import annotations

from uuid import UUID

from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from strategist.domain.modes import KeptThreadMode
from strategist.persistence.models import ConversationMode


async def read_thread_mode_row(
    session: AsyncSession, *, conversation_id: UUID
) -> KeptThreadMode | None:
    row = await session.get(ConversationMode, conversation_id, populate_existing=True)
    return None if row is None else KeptThreadMode.model_validate(row)


async def write_thread_mode_row(
    session: AsyncSession, *, conversation_id: UUID, kept: KeptThreadMode
) -> None:
    await session.execute(
        insert(ConversationMode)
        .values(
            conversation_id=conversation_id,
            mode=kept.mode,
            build_agent=kept.build_agent,
        )
        .on_conflict_do_update(
            index_elements=[ConversationMode.conversation_id],
            set_={"mode": kept.mode, "updated_at": func.now()},
        )
    )
