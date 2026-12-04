from __future__ import annotations

from dataclasses import dataclass

from assistant_core.capabilities.refused_calls import CallRefused
from veupathdb.domain.strategy import StrategyAst

from strategist.ai.lead.sub_agent_tools import LeadDeps
from strategist.ai.lead.undo_messages import (
    nothing_to_undo_message,
    unreadable_revision_message,
)
from strategist.domain.unread import Unread
from strategist.services.strategies.revision_ops import (
    AtTheEarlierRevision,
    NoEarlierRevision,
    undo_target,
)


@dataclass(frozen=True)
class UndoPair:
    live: StrategyAst
    stored: StrategyAst


async def strategy_to_undo_to(
    deps: LeadDeps, live: StrategyAst | None, no_earlier: str
) -> UndoPair:
    if live is None:
        raise CallRefused(no_earlier)
    async with deps.runtime.db_session_factory() as session:
        target = await undo_target(
            session, conversation_id=deps.state.conversation_id, live=live
        )
    match target:
        case Unread(reason=reason):
            raise CallRefused(unreadable_revision_message(reason))
        case NoEarlierRevision():
            raise CallRefused(no_earlier)
        case AtTheEarlierRevision():
            raise CallRefused(nothing_to_undo_message())
        case StrategyAst():
            return UndoPair(live=live, stored=target)
