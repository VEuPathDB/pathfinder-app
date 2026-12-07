from __future__ import annotations

import asyncio
from typing import Any
from uuid import UUID

from assistant_core.conversation.cancellation import turn_is_cancelled
from assistant_core.platform.db import async_session_factory
from assistant_core.platform.logging import get_logger
from langgraph.graph.state import CompiledStateGraph
from pydantic import BaseModel, ConfigDict

from strategist.services.strategies.abandoned_mint import delete_released_mint
from strategist.services.strategies.revision_ops import discard_turn_strategy_writes

CANCEL_POLL_INTERVAL_SECONDS = 1.0

logger = get_logger(__name__)


async def watch_for_cancel(
    *,
    conversation_id: UUID,
    turn_id: UUID,
    cancel_event: asyncio.Event,
) -> None:
    while not cancel_event.is_set():
        try:
            cancelled = await turn_is_cancelled(
                conversation_id=conversation_id,
                turn_id=turn_id,
            )
        except Exception:
            logger.exception(
                "Cancel watcher poll failed",
                conversation_id=str(conversation_id),
                turn_id=str(turn_id),
            )
            return
        if cancelled:
            cancel_event.set()
            return
        try:
            await asyncio.sleep(CANCEL_POLL_INTERVAL_SECONDS)
        except asyncio.CancelledError:
            return


async def restore_pre_turn_strategy(
    conversation_id: UUID,
    *,
    pre_turn_revision_id: int | None,
) -> None:
    """Undo a stopped turn's half-written strategy.

    The epilogue that follows reports the revision the thread is back on.
    """
    async with async_session_factory() as session:
        discarded = await discard_turn_strategy_writes(
            session,
            conversation_id=conversation_id,
            pre_turn_revision_id=pre_turn_revision_id,
        )
        await session.commit()
    await delete_released_mint(discarded.release)
    logger.info(
        "stopped turn strategy restored",
        conversation_id=str(conversation_id),
        restored=discarded.undone,
    )


class _StoppedWrites(BaseModel):
    model_config = ConfigDict(extra="ignore")

    thread_messages_json: str | None = None


async def keep_the_stopped_history(
    graph: CompiledStateGraph[Any, Any, Any, Any], config: Any
) -> None:
    stopped = await graph.aget_state(config)
    for task in stopped.tasks:
        if task.result is None:
            continue
        kept = _StoppedWrites.model_validate(task.result).thread_messages_json
        if kept is not None:
            await graph.aupdate_state(
                config, {"thread_messages_json": kept}, as_node=task.name
            )
