from __future__ import annotations

from uuid import UUID, uuid4

import pytest
from assistant_core.platform.db import async_session_factory
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from veupathdb.domain.parameters import MultiPickValue
from veupathdb.domain.strategy import StrategyAst, StrategyStepNode

from strategist.domain.modes import KeptThreadMode
from strategist.persistence.models import User
from strategist.persistence.repositories.conversation import ConversationRepository
from strategist.platform.config import get_settings
from strategist.platform.identity import STRATEGIST_ASSISTANT_ID
from strategist.services.conversations.thread_mode import thread_mode_of
from strategist.services.conversations.wdk_import import open_strategy
from strategist.services.strategies.wdk_sync import (
    ChatOwner,
    WdkChatSpec,
    upsert_chat,
)

ONE_AGENT = KeptThreadMode(build_agent="single")


@pytest.fixture
async def owner(
    session_maker: async_sessionmaker[AsyncSession],
    patch_app_db_engine: None,
    db_cleaner: None,
    monkeypatch: pytest.MonkeyPatch,
) -> User:
    del patch_app_db_engine, db_cleaner
    monkeypatch.setattr(get_settings(), "build_agent", "single")
    user = User(id=uuid4())
    async with session_maker() as session:
        session.add(user)
        await session.commit()
    return user


async def _kept(conversation_id: UUID) -> KeptThreadMode:
    async with async_session_factory() as session:
        return await thread_mode_of(session, conversation_id)


async def _synced(owner: User) -> UUID:
    async with async_session_factory() as session:
        conversation = await upsert_chat(
            conv_repo=ConversationRepository(session),
            owner=ChatOwner(user_id=owner.id, assistant_id=STRATEGIST_ASSISTANT_ID),
            site_id="plasmodb",
            created_here=False,
            spec=WdkChatSpec(
                wdk_id=42,
                name="from the website",
                strategy_ast=StrategyAst(
                    record_type="transcript",
                    root=StrategyStepNode(
                        id="step_a",
                        search_name="GenesByTaxon",
                        parameters={"organism": MultiPickValue(values=["Pf3D7"])},
                    ),
                ),
                record_type="transcript",
                is_saved=True,
                step_count=1,
            ),
        )
        await session.commit()
        return conversation.id


async def test_a_thread_opened_with_no_ids_takes_the_setting(owner: User) -> None:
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
    assert await _kept(opened) == ONE_AGENT


async def test_a_website_strategy_opened_in_a_new_thread_takes_the_setting(
    owner: User,
) -> None:
    assert await _kept(await _synced(owner)) == ONE_AGENT
