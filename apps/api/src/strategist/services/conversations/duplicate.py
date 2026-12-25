"""A copy of a thread: its strategy, its messages and its event log."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID, uuid4

from assistant_core.conversation.authz import get_visible_conversation
from assistant_core.persistence.models import Message
from assistant_core.persistence.repositories.message import MessagesRepository
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from veupathdb.domain.strategy import StrategyAst

from strategist.domain.strategy.revision import parse_strategy_ast
from strategist.domain.strategy.step_count import strategy_step_count
from strategist.persistence.models import (
    ConversationStrategy,
    ConversationStrategyView,
)
from strategist.persistence.repositories import ConversationRepository
from strategist.persistence.repositories.strategy_revision import (
    StrategyRevisionRepository,
)
from strategist.services.conversations.thread_mode import copy_thread_mode
from strategist.services.strategies.naming import name_after


@dataclass(frozen=True)
class DuplicatedConversation:
    id: UUID
    name: str


async def duplicate_conversation(
    session: AsyncSession, conversation_id: UUID, user_id: UUID
) -> DuplicatedConversation:
    """Copy a thread the user can see, and commit the copy."""
    repo = ConversationRepository(session)
    source = await get_visible_conversation(repo, conversation_id, user_id)
    source_strategy = await repo.get_strategy(conversation_id)
    msg_repo = MessagesRepository(session)
    new_conv = await repo.create(
        user_id=user_id,
        site_id=source.site_id,
        assistant_id=source.assistant_id,
        name=name_after(source.name, "Copy of {}"),
    )
    # Carry the strategy over (topology + params). WDK step ids are dropped
    # so the copy re-syncs as its own fresh WDK strategy instead of sharing
    # the source's steps; wdk_strategy_id stays None for the same reason.
    copied_ast = dict(source_strategy.strategy_ast)
    copied_ast.pop("wdkStepIds", None)
    copied_ast.pop("wdk_step_ids", None)
    if copied_ast:
        copied_ast["name"] = new_conv.name
        parsed = parse_strategy_ast(copied_ast)
        step_count = (
            strategy_step_count(parsed) if isinstance(parsed, StrategyAst) else 0
        )
        copied_strategy = ConversationStrategy(
            conversation_id=new_conv.id,
            strategy_ast=copied_ast,
            record_type=source_strategy.record_type,
            step_count=step_count or source_strategy.step_count,
        )
        session.add(copied_strategy)
        await session.flush()
        await StrategyRevisionRepository(session).record(
            new_conv.id,
            ConversationStrategyView.model_validate(copied_strategy),
            message_id=None,
        )
    await copy_thread_mode(
        session,
        source_conversation_id=conversation_id,
        target_conversation_id=new_conv.id,
    )
    copied_messages = [
        Message(
            id=uuid4(),
            conversation_id=new_conv.id,
            role=row.role,
            metadata_=dict(row.metadata_),
        )
        for row in await msg_repo.list_messages_for_conversation(conversation_id)
    ]
    if copied_messages:
        session.add_all(copied_messages)
    # Null task_id on copied chat events so deleting the source thread's
    # background_tasks never cascades into the duplicate's log.
    await session.execute(
        text(
            """
            INSERT INTO conversation_events (
                conversation_id, turn_id, task_id, chunk
            )
            SELECT :dst, turn_id, NULL, chunk
            FROM conversation_events
            WHERE conversation_id = :src AND task_id IS NULL
            ORDER BY id ASC
            """,
        ),
        {"src": str(conversation_id), "dst": str(new_conv.id)},
    )
    await session.commit()
    return DuplicatedConversation(id=new_conv.id, name=new_conv.name)
