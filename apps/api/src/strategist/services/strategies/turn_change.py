from __future__ import annotations

import asyncio
from collections.abc import Collection
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from veupathdb.domain.parameters import PHYLETIC_EXPRESSION_SEARCH, PhyleticTree
from veupathdb.domain.strategy import StrategyAst
from veupathdb_mcp.catalog import ortho_taxonomy

from strategist.domain.strategy.revision import parse_strategy_ast
from strategist.domain.strategy_change import (
    StrategyChange,
    searches_to_label,
    strategy_change,
)
from strategist.domain.unread import Unread
from strategist.persistence.models import StrategyRevisionView
from strategist.persistence.repositories.conversation import ConversationRepository
from strategist.persistence.repositories.strategy_revision import (
    StrategyRevisionRepository,
)
from strategist.services.strategies.sheet_params import (
    parameters_of_searches,
    read_sheets,
)
from strategist.services.strategies.turn_genes import moved_genes


def _tree(revision: StrategyRevisionView | None) -> StrategyAst | Unread | None:
    return None if revision is None else parse_strategy_ast(revision.strategy_ast)


async def _phyletic_tree(
    site_id: str, search_names: Collection[str]
) -> PhyleticTree | None:
    if PHYLETIC_EXPRESSION_SEARCH not in search_names:
        return None
    return await ortho_taxonomy(site_id)


async def turn_strategy_change(
    session: AsyncSession, *, conversation_id: UUID, message_id: UUID
) -> StrategyChange | None:
    revisions = StrategyRevisionRepository(session)
    last = await revisions.named_by(conversation_id, message_id=message_id)
    conversation = await ConversationRepository(session).get_by_id(conversation_id)
    if last is None or conversation is None:
        return None
    before = await revisions.before_the_turn(conversation_id, message_id=message_id)
    match _tree(before), _tree(last):
        case (Unread(), _) | (_, Unread()):
            return None
        case (was, now):
            search_names = searches_to_label(was, now)
            sheets, moved, phyletic_tree = await asyncio.gather(
                parameters_of_searches(
                    site_id=conversation.site_id, search_names=search_names
                ),
                moved_genes(revisions, conversation.site_id, before=before, last=last),
                _phyletic_tree(conversation.site_id, search_names),
            )
            change = strategy_change(
                revision_id=last.id,
                before=was,
                after=now,
                sheets=read_sheets(sheets),
                moved=moved,
                phyletic_tree=phyletic_tree,
            )
            await session.commit()
            return change


__all__ = ["turn_strategy_change"]
