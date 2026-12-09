"""Delete, dismiss and restore are durable when the service call returns.

The client refetches the sidebar as soon as the response arrives, and the
session dependency commits only after the response is sent, so a write that
waits for that teardown is invisible to the refetch.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from typing import NoReturn
from uuid import UUID, uuid4

import pytest
from assistant_core.conversation.checkpointer import lifespan_checkpointer
from assistant_core.persistence.models import Conversation
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from veupathdb.errors import WDKError

from strategist.persistence.models import ConversationStrategy, User
from strategist.persistence.repositories import ConversationRepository
from strategist.platform.config import get_settings
from strategist.platform.errors import SiteUnavailableError
from strategist.platform.identity import STRATEGIST_ASSISTANT_ID
from strategist.services.conversations import service
from strategist.services.conversations.service import ConversationService


@pytest.fixture
async def db_session(
    session_maker: async_sessionmaker[AsyncSession],
    db_cleaner: None,
) -> AsyncGenerator[AsyncSession]:
    del db_cleaner
    # A delete purges the thread's checkpoints, so the tables must exist.
    async with (
        lifespan_checkpointer(get_settings().database_url),
        session_maker() as session,
    ):
        yield session


async def _make_user(session: AsyncSession) -> User:
    user = User(id=uuid4())
    session.add(user)
    await session.flush()
    await session.commit()
    return user


async def _make_conversation(
    session: AsyncSession,
    owner: User,
    *,
    wdk_strategy_id: int | None = None,
    dismissed: bool = False,
) -> UUID:
    conversation = Conversation(
        assistant_id=STRATEGIST_ASSISTANT_ID,
        user_id=owner.id,
        site_id="plasmodb",
        name="Owner kinases",
        dismissed_at=datetime.now(UTC) if dismissed else None,
    )
    session.add(conversation)
    await session.flush()
    if wdk_strategy_id is not None:
        session.add(
            ConversationStrategy(
                conversation_id=conversation.id,
                wdk_strategy_id=wdk_strategy_id,
            ),
        )
        await session.flush()
    await session.commit()
    return conversation.id


async def test_delete_is_visible_to_the_next_request(
    db_session: AsyncSession,
    session_maker: async_sessionmaker[AsyncSession],
) -> None:
    owner = await _make_user(db_session)
    conversation_id = await _make_conversation(db_session, owner)

    await ConversationService(db_session).delete(
        conversation_id,
        owner.id,
        delete_from_wdk=False,
        cascade=False,
    )

    async with session_maker() as fresh:
        assert (
            await fresh.get(Conversation, conversation_id),
            await ConversationRepository(fresh).get_by_id(conversation_id),
        ) == (None, None)


async def test_dismiss_of_a_wdk_linked_chat_is_visible_to_the_next_request(
    db_session: AsyncSession,
    session_maker: async_sessionmaker[AsyncSession],
) -> None:
    """Delete without ``deleteFromWdk`` soft-deletes and leaves WDK alone."""
    owner = await _make_user(db_session)
    conversation_id = await _make_conversation(
        db_session,
        owner,
        wdk_strategy_id=555,
    )

    await ConversationService(db_session).delete(
        conversation_id,
        owner.id,
        delete_from_wdk=False,
        cascade=False,
    )

    async with session_maker() as fresh:
        stored = await ConversationRepository(fresh).get_by_id(conversation_id)
    assert stored is not None
    assert (stored.id, stored.dismissed_at is not None) == (conversation_id, True)


async def test_restore_is_visible_to_the_next_request(
    db_session: AsyncSession,
    session_maker: async_sessionmaker[AsyncSession],
) -> None:
    owner = await _make_user(db_session)
    conversation_id = await _make_conversation(
        db_session,
        owner,
        wdk_strategy_id=555,
        dismissed=True,
    )

    await ConversationService(db_session).restore(conversation_id, owner.id)

    async with session_maker() as fresh:
        stored = await ConversationRepository(fresh).get_by_id(conversation_id)
    assert stored is not None
    assert (stored.id, stored.dismissed_at) == (conversation_id, None)


_DOWN = WDKError("Service Unavailable", status=503)


class _Unanswering:
    async def delete_strategy(self, strategy_id: int) -> NoReturn:
        del strategy_id
        raise _DOWN


async def test_a_site_delete_that_failed_keeps_the_thread(
    db_session: AsyncSession,
    session_maker: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(service, "get_strategy_api", lambda _site: _Unanswering())
    owner = await _make_user(db_session)
    conversation_id = await _make_conversation(db_session, owner, wdk_strategy_id=555)

    with pytest.raises(SiteUnavailableError) as refused:
        await ConversationService(db_session).delete(
            conversation_id, owner.id, delete_from_wdk=True, cascade=False
        )

    async with session_maker() as fresh:
        stored = await ConversationRepository(fresh).get_by_id(conversation_id)
    assert (stored is not None, refused.value.detail) == (
        True,
        (
            "Could not connect to plasmodb (the strategy on the site was not "
            "deleted, so the conversation is kept: HTTP 503: VEuPathDB service "
            "error: Service Unavailable)."
        ),
    )
