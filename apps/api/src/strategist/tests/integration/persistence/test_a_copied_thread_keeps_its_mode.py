from __future__ import annotations

from uuid import UUID, uuid4

import pytest
from assistant_core.persistence.models import Conversation
from assistant_core.persistence.repositories.message import MessagesRepository
from assistant_core.platform import db

from strategist.domain.modes import KeptThreadMode
from strategist.persistence.models import User
from strategist.platform.config import get_settings
from strategist.platform.identity import STRATEGIST_ASSISTANT_ID
from strategist.services.conversations.duplicate import duplicate_conversation
from strategist.services.conversations.fork import fork_conversation
from strategist.services.conversations.revert import revert_conversation_to_message
from strategist.services.conversations.thread_mode import (
    keep_thread_mode,
    open_thread_mode,
    thread_mode_of,
)


async def _explore_thread(
    user_id: UUID, monkeypatch: pytest.MonkeyPatch, *, kept: bool = True
) -> tuple[UUID, list[UUID]]:
    conversation_id = uuid4()
    monkeypatch.setattr(get_settings(), "build_agent", "single")
    async with db.async_session_factory() as session:
        session.add(User(id=user_id))
        await session.flush()
        session.add(
            Conversation(
                id=conversation_id,
                user_id=user_id,
                site_id="plasmodb",
                assistant_id=STRATEGIST_ASSISTANT_ID,
                name="Stages",
            )
        )
        await session.flush()
        if kept:
            await open_thread_mode(
                session,
                conversation_id=conversation_id,
                assistant_id=STRATEGIST_ASSISTANT_ID,
            )
            await keep_thread_mode(
                session, conversation_id=conversation_id, mode="explore"
            )
        await session.commit()
    if kept:
        monkeypatch.setattr(get_settings(), "build_agent", "pipeline")
    message_ids: list[UUID] = []
    for role in ("user", "assistant", "user", "assistant"):
        async with db.async_session_factory() as session:
            message_id = uuid4()
            await MessagesRepository(session).insert_message(
                message_id=message_id,
                conversation_id=conversation_id,
                role=role,
                metadata={"mode": "explore"},
            )
            await session.commit()
            message_ids.append(message_id)
    return conversation_id, message_ids


async def _mode(conversation_id: UUID) -> KeptThreadMode:
    async with db.async_session_factory() as session:
        return await thread_mode_of(session, conversation_id)


EXPLORE_ON_ONE_AGENT = KeptThreadMode(mode="explore", build_agent="single")


async def test_a_branch_opens_on_the_source_threads_mode(
    patch_app_db_engine: None, db_cleaner: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    del patch_app_db_engine, db_cleaner
    user_id = uuid4()
    source_id, message_ids = await _explore_thread(user_id, monkeypatch)
    async with db.async_session_factory() as session:
        fork = await fork_conversation(
            session,
            source_conversation_id=source_id,
            from_message_id=message_ids[1],
            user_id=user_id,
        )
        await session.commit()
        fork_id = fork.id
    assert await _mode(fork_id) == EXPLORE_ON_ONE_AGENT


async def test_a_copy_opens_on_the_source_threads_mode(
    patch_app_db_engine: None, db_cleaner: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    del patch_app_db_engine, db_cleaner
    user_id = uuid4()
    source_id, _ = await _explore_thread(user_id, monkeypatch)
    async with db.async_session_factory() as session:
        copy = await duplicate_conversation(session, source_id, user_id)
    assert await _mode(copy.id) == EXPLORE_ON_ONE_AGENT


async def test_a_revert_keeps_the_threads_mode(
    patch_app_db_engine: None, db_cleaner: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    del patch_app_db_engine, db_cleaner
    user_id = uuid4()
    conversation_id, message_ids = await _explore_thread(user_id, monkeypatch)
    async with db.async_session_factory() as session:
        await revert_conversation_to_message(
            session,
            conversation_id=conversation_id,
            target_message_id=message_ids[2],
            user_id=user_id,
        )
        await session.commit()
    assert await _mode(conversation_id) == EXPLORE_ON_ONE_AGENT


async def _a_typed_message(conversation_id: UUID) -> None:
    async with db.async_session_factory() as session:
        await keep_thread_mode(session, conversation_id=conversation_id, mode="build")
        await session.commit()


BUILD_ON_THE_PIPELINE = KeptThreadMode(mode="build", build_agent="pipeline")


async def test_a_branch_of_a_thread_with_no_row_stays_on_the_pipeline(
    patch_app_db_engine: None, db_cleaner: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    del patch_app_db_engine, db_cleaner
    user_id = uuid4()
    source_id, message_ids = await _explore_thread(user_id, monkeypatch, kept=False)
    async with db.async_session_factory() as session:
        fork = await fork_conversation(
            session,
            source_conversation_id=source_id,
            from_message_id=message_ids[1],
            user_id=user_id,
        )
        await session.commit()
        fork_id = fork.id
    await _a_typed_message(fork_id)
    assert await _mode(fork_id) == BUILD_ON_THE_PIPELINE


async def test_a_copy_of_a_thread_with_no_row_stays_on_the_pipeline(
    patch_app_db_engine: None, db_cleaner: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    del patch_app_db_engine, db_cleaner
    user_id = uuid4()
    source_id, _ = await _explore_thread(user_id, monkeypatch, kept=False)
    async with db.async_session_factory() as session:
        copy = await duplicate_conversation(session, source_id, user_id)
    await _a_typed_message(copy.id)
    assert await _mode(copy.id) == BUILD_ON_THE_PIPELINE
