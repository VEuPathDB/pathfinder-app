from __future__ import annotations

from uuid import uuid4

import pytest
from assistant_core.conversation.event_writer import ChatEventWriter
from assistant_core.persistence.models import Conversation, ConversationEvent
from assistant_core.platform import db
from sqlalchemy import select

from strategist.persistence.models import User
from strategist.platform.identity import STRATEGIST_ASSISTANT_ID


@pytest.mark.asyncio
async def test_writer_persists_and_notifies(
    patch_app_db_engine: None,
    db_cleaner: None,
) -> None:
    del patch_app_db_engine, db_cleaner
    user_id = uuid4()
    conv_id = uuid4()
    turn_id = uuid4()

    async with db.async_session_factory() as session:
        session.add(User(id=user_id))
        session.add(
            Conversation(
                assistant_id=STRATEGIST_ASSISTANT_ID,
                id=conv_id,
                user_id=user_id,
                site_id="plasmodb",
                name="t",
            ),
        )
        await session.commit()

    writer = ChatEventWriter(conversation_id=conv_id, turn_id=turn_id)
    await writer.write({"type": "text-delta", "id": "a", "delta": "hi"})
    event_id = await writer.flush()
    assert event_id > 0

    async with db.async_session_factory() as session:
        rows = (
            await session.scalars(
                select(ConversationEvent)
                .where(ConversationEvent.conversation_id == conv_id)
                .order_by(ConversationEvent.id),
            )
        ).all()
        assert len(rows) == 1
        assert rows[0].turn_id == turn_id
        assert rows[0].chunk == {"type": "text-delta", "id": "a", "delta": "hi"}
        assert rows[0].id == event_id
