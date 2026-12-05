"""The turn-scoped reads and writes the assistant graph makes on a thread."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from uuid import uuid4

import pytest
from assistant_core.persistence.models import Conversation
from assistant_core.platform.db import async_session_factory
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from veupathdb.domain.strategy import StrategyAst, StrategyStepNode

from strategist.domain.turn_writes import TurnWrites
from strategist.persistence.models import (
    ConversationStrategy,
    ConversationStrategyView,
    User,
)
from strategist.persistence.repositories import ConversationRepository
from strategist.persistence.repositories.strategy_revision import (
    StrategyRevisionRepository,
)
from strategist.platform.identity import STRATEGIST_ASSISTANT_ID
from strategist.services.conversations.turns import (
    load_conversation,
    name_conversation_if_unnamed,
    turn_start_revision_id,
    writes_named_by,
)


@pytest.fixture
async def db_session(
    session_maker: async_sessionmaker[AsyncSession],
    patch_app_db_engine: None,
    db_cleaner: None,
) -> AsyncGenerator[AsyncSession]:
    del patch_app_db_engine, db_cleaner
    async with session_maker() as session:
        yield session


async def _thread(session: AsyncSession, *, name: str = "") -> Conversation:
    owner = User(id=uuid4())
    conversation = Conversation(
        assistant_id=STRATEGIST_ASSISTANT_ID,
        user_id=owner.id,
        site_id="plasmodb",
        name=name,
    )
    session.add_all([owner, conversation])
    await session.flush()
    await session.commit()
    return conversation


async def test_load_conversation_reads_the_row(db_session: AsyncSession) -> None:
    conversation = await _thread(db_session, name="kinases")

    loaded = await load_conversation(conversation.id)

    assert loaded is not None
    assert (loaded.name, loaded.site_id) == ("kinases", "plasmodb")


async def test_load_conversation_reports_no_row(db_session: AsyncSession) -> None:
    conversation = await _thread(db_session, name="kinases")

    rows = [
        await load_conversation(conversation.id),
        await load_conversation(uuid4()),
    ]

    assert [None if row is None else row.name for row in rows] == ["kinases", None]


async def test_an_unnamed_thread_takes_the_generated_title(
    db_session: AsyncSession,
) -> None:
    conversation = await _thread(db_session)

    named = await name_conversation_if_unnamed(conversation.id, title="Kinase hunt")

    assert named is True
    reloaded = await load_conversation(conversation.id)
    assert reloaded is not None
    assert reloaded.name == "Kinase hunt"


async def test_a_named_thread_keeps_its_name(db_session: AsyncSession) -> None:
    conversation = await _thread(db_session, name="chosen by the user")

    named = await name_conversation_if_unnamed(conversation.id, title="Kinase hunt")

    assert named is False
    reloaded = await load_conversation(conversation.id)
    assert reloaded is not None
    assert reloaded.name == "chosen by the user"


async def test_turn_start_revision_id_names_the_newest_snapshot(
    db_session: AsyncSession,
) -> None:
    conversation = await _thread(db_session)
    before = await turn_start_revision_id(conversation.id)
    repo = StrategyRevisionRepository(db_session)
    first = await repo.record(
        conversation.id,
        ConversationStrategyView(record_type="transcript", step_count=1),
    )
    second = await repo.record(
        conversation.id,
        ConversationStrategyView(record_type="transcript", step_count=2),
    )
    await db_session.commit()
    assert first is not None
    assert second is not None

    assert [before, await turn_start_revision_id(conversation.id)] == [
        None,
        second.id,
    ]


async def test_a_snapshot_written_in_a_turn_carries_the_turn_s_message(
    db_session: AsyncSession,
) -> None:
    conversation = await _thread(db_session)
    message_id = uuid4()

    with writes_named_by(
        TurnWrites(conversation_id=conversation.id, message_id=message_id)
    ):
        revision = await StrategyRevisionRepository(db_session).record(
            conversation.id,
            ConversationStrategyView(record_type="transcript", step_count=1),
        )
    outside = await StrategyRevisionRepository(db_session).record(
        conversation.id,
        ConversationStrategyView(record_type="transcript", step_count=2),
    )
    await db_session.commit()

    assert (
        None if revision is None else revision.message_id,
        None if outside is None else outside.message_id,
    ) == (message_id, None)


async def test_the_title_reaches_the_stored_strategy(db_session: AsyncSession) -> None:
    conversation = await _thread(db_session)
    db_session.add(
        ConversationStrategy(
            conversation_id=conversation.id,
            strategy_ast=StrategyAst(
                record_type="transcript",
                name="New Conversation",
                root=StrategyStepNode(id="step_a", search_name="GenesByTaxon"),
            ).model_dump(by_alias=True, exclude_none=True, mode="json"),
        )
    )
    await db_session.commit()

    await name_conversation_if_unnamed(conversation.id, title="Kinase hunt")

    async with async_session_factory() as session:
        stored = await ConversationRepository(session).get_strategy(conversation.id)
    assert stored.strategy_ast.get("name") == "Kinase hunt"
