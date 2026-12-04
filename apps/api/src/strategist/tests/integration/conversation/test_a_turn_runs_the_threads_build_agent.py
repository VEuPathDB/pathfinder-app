from __future__ import annotations

import asyncio
from uuid import uuid4

import pytest
from assistant_core.persistence.models import Conversation
from assistant_core.spec import TurnContextRequest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from strategist.assistants.strategist_spec import build_turn_context
from strategist.persistence.models import User
from strategist.platform.config import get_settings
from strategist.platform.identity import STRATEGIST_ASSISTANT_ID
from strategist.services.conversations.thread_mode import (
    keep_thread_mode,
    open_thread_mode,
)


async def _thread(
    session_maker: async_sessionmaker[AsyncSession], *, opened: bool
) -> Conversation:
    user_id = uuid4()
    conversation = Conversation(
        assistant_id=STRATEGIST_ASSISTANT_ID,
        id=uuid4(),
        user_id=user_id,
        site_id="plasmodb",
        name="kinases",
    )
    async with session_maker() as session:
        session.add(User(id=user_id))
        await session.flush()
        session.add(conversation)
        await session.flush()
        if opened:
            await open_thread_mode(
                session,
                conversation_id=conversation.id,
                assistant_id=STRATEGIST_ASSISTANT_ID,
            )
        await keep_thread_mode(session, conversation_id=conversation.id, mode="build")
        await session.commit()
    return conversation


def _request(conversation: Conversation) -> TurnContextRequest:
    return TurnContextRequest(
        conversation=conversation,
        site_id="plasmodb",
        user_id=conversation.user_id,
        memory_store=None,
        cancel_event=asyncio.Event(),
        phase_models={},
        phase_reasoning={},
    )


async def test_a_turn_runs_the_build_agent_its_thread_was_created_with(
    patch_app_db_engine: None,
    db_cleaner: None,
    session_maker: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    del patch_app_db_engine, db_cleaner
    monkeypatch.setattr(get_settings(), "build_agent", "single")
    thread = await _thread(session_maker, opened=True)
    monkeypatch.setattr(get_settings(), "build_agent", "pipeline")

    context = await build_turn_context(_request(thread))

    assert context.build_agent == "single"


async def test_a_turn_of_a_thread_begun_before_runs_the_pipeline(
    patch_app_db_engine: None,
    db_cleaner: None,
    session_maker: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    del patch_app_db_engine, db_cleaner
    monkeypatch.setattr(get_settings(), "build_agent", "single")
    thread = await _thread(session_maker, opened=False)

    context = await build_turn_context(_request(thread))

    assert context.build_agent == "pipeline"
