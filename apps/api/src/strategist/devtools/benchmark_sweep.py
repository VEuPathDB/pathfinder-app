"""Delete temporary WDK strategies created by a benchmark case."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

import structlog
from assistant_core.platform.db import async_session_factory
from veupathdb.errors import WDKError
from veupathdb.wdk import get_strategy_api

from strategist.jobs.auth_context import attach_application, attach_wdk_auth
from strategist.persistence.models import ConversationStrategyView
from strategist.persistence.repositories import ConversationRepository

logger = structlog.get_logger(__name__)
_NOT_FOUND = 404


async def persisted_strategy(conversation_id: UUID) -> ConversationStrategyView:
    async with async_session_factory() as session:
        return await ConversationRepository(session).get_strategy(conversation_id)


async def sweep_case_strategies(
    site_id: str,
    conversation_ids: Sequence[UUID],
    *,
    wdk_token: str | None,
) -> int:
    """Delete WDK strategies opened by *conversation_ids*; return count deleted."""
    strategy_ids: list[int] = []
    seen: set[int] = set()
    for cid in conversation_ids:
        view = await persisted_strategy(cid)
        sid = view.wdk_strategy_id
        if sid is not None and sid not in seen:
            seen.add(sid)
            strategy_ids.append(sid)

    if not strategy_ids:
        return 0

    deleted = 0
    async with attach_application(), attach_wdk_auth(wdk_token):
        api = get_strategy_api(site_id)
        for sid in strategy_ids:
            try:
                await api.delete_strategy(sid)
                deleted += 1
            except WDKError as exc:
                if exc.status == _NOT_FOUND:
                    logger.warning(
                        "WDK strategy already deleted before sweep",
                        site_id=site_id,
                        wdk_strategy_id=sid,
                    )
                    continue
                raise
    return deleted


__all__ = ["persisted_strategy", "sweep_case_strategies"]
