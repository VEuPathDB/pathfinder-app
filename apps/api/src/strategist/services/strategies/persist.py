"""Persist a strategy graph's AST to its conversation row.

Writes under the thread's strategy lock. A caller that already owns that
lock passes its session on the context, so its read and this write are one
transaction; a caller that does not takes the lock for the write alone.
"""

from __future__ import annotations

from assistant_core.platform.logging import get_logger
from veupathdb.domain.strategy import StrategyAst, walk
from veupathdb.errors import VEuPathDBError

from strategist.domain.strategy.session import StrategyGraph
from strategist.domain.strategy.step_count import strategy_step_count
from strategist.persistence.models import ConversationStrategyView
from strategist.persistence.repositories import ConversationRepository
from strategist.persistence.repositories.conversation_update import (
    ConversationUpdate,
)
from strategist.platform.errors import AppError, ErrorCode
from strategist.services.site_errors import site_words
from strategist.services.strategies.context import StrategyMutationContext
from strategist.services.strategies.sync import SyncResult
from strategist.services.strategies.sync_state import ensure_sync_state
from strategist.services.strategies.write_lock import strategy_write_scope

logger = get_logger(__name__)


async def persist_strategy_ast_to_conversation(
    *,
    deps: StrategyMutationContext,
    graph: StrategyGraph,
    sync_result: SyncResult | None,
) -> None:
    """Write ``conversation_strategies.strategy_ast`` from the current graph.

    Re-fetches the row inside the lock to merge any persisted
    ``wdk_step_ids`` the agent didn't see this turn.

    On a partial WDK push the caller passes ``sync_result=None`` so the
    new ``wdk_strategy_id`` is not written; only the incremental
    ``wdk_step_ids`` land.
    """
    if deps.conversation_id is None:
        return
    sync_state = deps.strategy_session.sync_state
    agent_ast = graph.to_strategy_ast(sync_state=sync_state)
    if agent_ast is None:
        # No steps at all. Several roots is a normal mid-edit state and is
        # carried in ``detached_roots``, not skipped.
        await _clear_persisted_strategy(deps)
        return
    scope = strategy_write_scope(deps)
    if scope is None:
        return
    try:
        async with scope as session:
            repo = ConversationRepository(session)
            current = await repo.get_strategy(deps.conversation_id)
            merged_ast = _merge_agent_ast_into_current(current, agent_ast)
            wdk_strategy_id_to_write = (
                sync_result.wdk_strategy_id
                if sync_result is not None
                else current.wdk_strategy_id
            )
            minted = _minted(sync_result)
            await repo.update_conversation(
                deps.conversation_id,
                ConversationUpdate(
                    strategy_ast=merged_ast,
                    record_type=merged_ast.record_type or None,
                    wdk_strategy_id=wdk_strategy_id_to_write,
                    wdk_strategy_id_set=sync_result is not None,
                    wdk_strategy_created_here=True if minted else None,
                    is_saved=False if minted else None,
                    step_count=strategy_step_count(merged_ast),
                    replaced_wdk_step_ids=list(
                        ensure_sync_state(deps.strategy_session).replaced_wdk_step_ids
                    ),
                ),
            )
    except (VEuPathDBError, OSError, RuntimeError) as exc:
        logger.warning(
            "Failed to persist strategy AST to conversation",
            conversation_id=str(deps.conversation_id),
            error=str(exc),
        )
        raise _not_saved(exc) from exc


def _not_saved(exc: Exception) -> AppError:
    return AppError(
        code=ErrorCode.STRATEGY_NOT_SAVED,
        title="The strategy was not saved",
        status=503,
        detail=f"The strategy was not saved: {site_words(exc)}",
    )


def _minted(sync_result: SyncResult | None) -> bool:
    """A sync that created the strategy claims it and records it as unsaved,
    because VEuPathDB creates it unsaved; every other sync leaves both as they
    stand."""
    return sync_result is not None and sync_result.created_wdk_strategy


async def _clear_persisted_strategy(deps: StrategyMutationContext) -> None:
    """Blank the built strategy after the last step is deleted."""
    scope = strategy_write_scope(deps)
    if scope is None or deps.conversation_id is None:
        return
    try:
        async with scope as session:
            await ConversationRepository(session).clear_strategy(
                deps.conversation_id,
            )
    except (VEuPathDBError, OSError, RuntimeError) as exc:
        logger.warning(
            "Failed to clear strategy AST on conversation",
            conversation_id=str(deps.conversation_id),
            error=str(exc),
        )
        raise _not_saved(exc) from exc


def _merge_agent_ast_into_current(
    current: ConversationStrategyView,
    agent_ast: StrategyAst,
) -> StrategyAst:
    """Write the agent's AST but preserve persisted ``wdk_step_ids`` it lacks.

    The agent owns the graph topology (it just mutated it). The persisted
    ``wdk_step_ids`` may include steps the agent already knows about; the
    union keeps any IDs a concurrent writer landed for steps the agent
    did not push this turn. When persisted state is missing entirely
    (fresh chat), use the agent view as-is.
    """
    persisted_ast = current.strategy_ast
    if not persisted_ast:
        return agent_ast
    persisted = StrategyAst.model_validate(persisted_ast)
    surviving = {
        step.id
        for root in (agent_ast.root, *agent_ast.detached_roots)
        for step in walk(root)
    }
    merged_step_ids = {
        step_id: wdk_id
        for step_id, wdk_id in (persisted.wdk_step_ids or {}).items()
        if step_id in surviving
    }
    merged_step_ids.update(
        {
            step_id: wdk_id
            for step_id, wdk_id in (agent_ast.wdk_step_ids or {}).items()
            if step_id in surviving
        }
    )
    return agent_ast.model_copy(update={"wdk_step_ids": merged_step_ids})
