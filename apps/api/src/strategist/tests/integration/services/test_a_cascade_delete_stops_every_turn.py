from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID, uuid4

import pytest
from assistant_core.conversation.cancellation import stop_turns_before_delete
from assistant_core.conversation.event_writer import ChatEventWriter
from assistant_core.conversation.ui_message_reducer import (
    USER_MESSAGE_CHUNK_TYPE,
    user_message_chunk,
)
from assistant_core.persistence.models import Conversation, ConversationEvent
from assistant_core.persistence.repositories.conversation import (
    ConversationRepository,
    ThreadRemoval,
)
from assistant_core.platform.db import async_session_factory
from assistant_core.tasks.chat_turn import defer_chat_turn
from procrastinate.testing import InMemoryConnector
from sqlalchemy import select

from strategist.persistence.models import User
from strategist.platform.identity import STRATEGIST_ASSISTANT_ID
from strategist.services.conversations import service
from strategist.services.conversations.service import ConversationService


async def _user() -> UUID:
    user_id = uuid4()
    async with async_session_factory() as session:
        session.add(User(id=user_id))
        await session.commit()
    return user_id


async def _thread(user_id: UUID, parent: UUID | None = None) -> UUID:
    conversation_id = uuid4()
    async with async_session_factory() as session:
        session.add(
            Conversation(
                assistant_id=STRATEGIST_ASSISTANT_ID,
                id=conversation_id,
                user_id=user_id,
                site_id="plasmodb",
                name="kinases",
                parent_conversation_id=parent,
            )
        )
        await session.commit()
    return conversation_id


async def _queued_turn(conversation_id: UUID) -> UUID:
    turn_id = uuid4()
    await ChatEventWriter(conversation_id=conversation_id, turn_id=turn_id).write(
        user_message_chunk(
            message_id=str(uuid4()), parts=[{"type": "text", "text": "kinases"}]
        ),
    )
    await defer_chat_turn(
        conversation_id=conversation_id,
        payload={
            "turnId": str(turn_id),
            "body": {"conversationId": str(conversation_id)},
        },
    )
    return turn_id


async def _chunk_types(conversation_id: UUID) -> list[str]:
    async with async_session_factory() as session:
        rows = await session.scalars(
            select(ConversationEvent)
            .where(ConversationEvent.conversation_id == conversation_id)
            .order_by(ConversationEvent.id),
        )
        return [str(row.chunk["type"]) for row in rows]


async def test_a_cascade_delete_ends_the_turn_of_a_branch_before_its_rows_go(
    db_cleaner: None,
    in_memory_jobs: InMemoryConnector,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    del db_cleaner, in_memory_jobs
    user_id = await _user()
    root = await _thread(user_id)
    branch = await _thread(user_id, parent=root)
    await _queued_turn(branch)
    seen: list[list[str]] = []
    delete = ConversationRepository.delete

    async def _seen_then_deleted(
        repo: ConversationRepository, removal: ThreadRemoval
    ) -> None:
        seen.append(await _chunk_types(branch))
        await delete(repo, removal)

    monkeypatch.setattr(ConversationRepository, "delete", _seen_then_deleted)

    async with async_session_factory() as session:
        await ConversationService(session).delete(
            root, user_id, delete_from_wdk=False, cascade=True
        )

    assert seen == [
        [USER_MESSAGE_CHUNK_TYPE, "data-turn-stopped", "finish", "done"],
    ]


async def test_a_branch_forked_while_the_turns_stop_keeps_its_row(
    db_cleaner: None,
    in_memory_jobs: InMemoryConnector,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    del db_cleaner, in_memory_jobs
    user_id = await _user()
    root = await _thread(user_id)
    branch = await _thread(user_id, parent=root)
    late: list[UUID] = []

    async def _stopped_then_forked(conversation_ids: Sequence[UUID]) -> None:
        await stop_turns_before_delete(conversation_ids)
        late.append(await _thread(user_id, parent=branch))

    monkeypatch.setattr(service, "stop_turns_before_delete", _stopped_then_forked)

    async with async_session_factory() as session:
        await ConversationService(session).delete(
            root, user_id, delete_from_wdk=False, cascade=True
        )

    async with async_session_factory() as session:
        rows = (
            await session.execute(
                select(Conversation.id, Conversation.parent_conversation_id).where(
                    Conversation.id.in_([root, branch, *late])
                )
            )
        ).all()
    assert [tuple(row) for row in rows] == [(late[0], None)]
