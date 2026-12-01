from __future__ import annotations

from collections.abc import AsyncGenerator
from uuid import uuid4

import pytest
from assistant_core.platform.db import async_session_factory
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from strategist.persistence.models import User
from strategist.platform.identity import STRATEGIST_ASSISTANT_ID
from strategist.services.conversations.turns import (
    load_conversation,
    name_conversation_if_unnamed,
)
from strategist.services.conversations.wdk_import import open_strategy


@pytest.fixture
async def db_session(
    session_maker: async_sessionmaker[AsyncSession],
    patch_app_db_engine: None,
    db_cleaner: None,
) -> AsyncGenerator[AsyncSession]:
    del patch_app_db_engine, db_cleaner
    async with session_maker() as session:
        yield session


async def test_a_thread_opened_with_no_ids_is_unnamed_until_its_first_title(
    db_session: AsyncSession,
) -> None:
    owner = User(id=uuid4())
    db_session.add(owner)
    await db_session.commit()
    async with async_session_factory() as session:
        opened = await open_strategy(
            session,
            conversation_id=None,
            wdk_strategy_id=None,
            site_id="plasmodb",
            user_id=owner.id,
            assistant_id=STRATEGIST_ASSISTANT_ID,
        )
        await session.commit()
    before = await load_conversation(opened)

    written = await name_conversation_if_unnamed(opened, title="Kinase hunt")

    after = await load_conversation(opened)
    assert (
        None if before is None else before.name,
        written,
        None if after is None else after.name,
    ) == ("", True, "Kinase hunt")
