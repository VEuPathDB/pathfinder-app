from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

import pytest
from assistant_core.conversation.checkpointer import lifespan_checkpointer
from assistant_core.platform import db
from langgraph.checkpoint.base import empty_checkpoint
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from pydantic_ai.messages import (
    ModelMessagesTypeAdapter,
    ModelRequest,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)

from strategist.assistants.copies import copy_rewrite
from strategist.platform.config import get_settings
from strategist.services.conversations.sharing import (
    ShareSettings,
    copy_shared,
    set_share,
)
from strategist.tests.integration.persistence._thread_surgery import (
    add_assistant_message,
    add_user_message,
    seed_conversation,
    seed_user,
)

_HISTORY = ModelMessagesTypeAdapter.dump_json(
    [
        ModelRequest(parts=[UserPromptPart(content="Find kinases")]),
        ModelResponse(
            parts=[ToolCallPart("read_my_strategies", {}, tool_call_id="c1")]
        ),
        ModelRequest(
            parts=[
                ToolReturnPart(
                    tool_name="read_my_strategies",
                    content="Kinases in blood stages: 40 genes",
                    tool_call_id="c1",
                )
            ]
        ),
        ModelResponse(parts=[TextPart(content="Your saved strategy holds 40.")]),
    ]
).decode()


@pytest.fixture
async def saver(patch_app_db_engine: None) -> AsyncIterator[AsyncPostgresSaver]:
    del patch_app_db_engine
    async with lifespan_checkpointer(get_settings().database_url) as opened:
        yield opened


def _thread(thread_id: object) -> Any:
    return {"configurable": {"thread_id": str(thread_id), "checkpoint_ns": ""}}


async def _stored_history(saver: AsyncPostgresSaver, thread_id: object) -> object:
    saved = await saver.aget_tuple(_thread(thread_id))
    assert saved is not None
    return saved.checkpoint["channel_values"]["thread_messages_json"]


@pytest.mark.usefixtures("db_cleaner")
async def test_a_copy_carries_the_history(saver: AsyncPostgresSaver) -> None:
    owner, viewer = await seed_user(), await seed_user()
    conversation_id = await seed_conversation(owner)
    await add_user_message(conversation_id)
    await add_assistant_message(conversation_id)
    checkpoint = empty_checkpoint()
    version = saver.get_next_version(None, None)
    checkpoint["channel_values"] = {"thread_messages_json": _HISTORY}
    checkpoint["channel_versions"] = {"thread_messages_json": version}
    await saver.aput(
        _thread(conversation_id),
        checkpoint,
        {"source": "loop", "step": 1, "parents": {}},
        {"thread_messages_json": version},
    )
    async with db.async_session_factory() as session:
        shared = await set_share(
            session,
            conversation_id=conversation_id,
            user_id=owner,
            settings=ShareSettings(public=True, allow_copy=True),
        )
        copy = await copy_shared(
            session,
            token=shared.share.token,
            password="",
            user_id=viewer,
            rewrite_for=copy_rewrite,
        )
        await session.commit()

    assert await _stored_history(saver, copy.id) == _HISTORY
    assert await _stored_history(saver, conversation_id) == _HISTORY
