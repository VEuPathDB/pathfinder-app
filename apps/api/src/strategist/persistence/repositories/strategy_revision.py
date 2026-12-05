"""The append log of a thread's strategy, and the reads fork and revert need."""

from __future__ import annotations

from contextvars import ContextVar
from datetime import datetime
from uuid import UUID

from sqlalchemy import delete, desc, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from veupathdb.domain.strategy import StrategyAst

from strategist.domain.root_genes import RootGenes
from strategist.domain.strategy.revision import (
    parse_strategy_ast,
    strategy_revision_of_raw,
    without_wdk_ids,
)
from strategist.domain.turn_writes import TurnWrites
from strategist.persistence.models import (
    ConversationStrategyView,
    StrategyRevision,
    StrategyRevisionView,
)
from strategist.persistence.rows import rows_changed

__all__ = ["THE_TURNS_WRITES", "StrategyRevisionRepository"]


THE_TURNS_WRITES: ContextVar[TurnWrites | None] = ContextVar(
    "the_turns_writes", default=None
)


def _the_turns_message() -> UUID | None:
    turn = THE_TURNS_WRITES.get()
    return None if turn is None else turn.message_id


class StrategyRevisionRepository:
    """Append and read the strategy snapshots of one thread."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def record(
        self,
        conversation_id: UUID,
        strategy: ConversationStrategyView,
        *,
        message_id: UUID | None = None,
    ) -> StrategyRevisionView | None:
        """Append the strategy's current state. A repeat of the newest row is
        not appended twice."""
        revision = strategy_revision_of_raw(strategy.strategy_ast)
        match parse_strategy_ast(strategy.strategy_ast):
            case StrategyAst(name=named):
                name = named
            case _:
                name = None
        latest = await self.latest(conversation_id)
        if (
            latest is not None
            and latest.revision == revision
            and latest.wdk_strategy_id == strategy.wdk_strategy_id
            and latest.wdk_strategy_created_here == strategy.wdk_strategy_created_here
            and latest.is_saved == strategy.is_saved
            and latest.step_count == strategy.step_count
        ):
            return latest
        row = StrategyRevision(
            conversation_id=conversation_id,
            revision=revision,
            record_type=strategy.record_type,
            strategy_ast=dict(strategy.strategy_ast),
            step_count=strategy.step_count,
            wdk_strategy_id=strategy.wdk_strategy_id,
            wdk_strategy_created_here=strategy.wdk_strategy_created_here,
            is_saved=strategy.is_saved,
            name=name,
            message_id=message_id or _the_turns_message(),
        )
        self.session.add(row)
        await self.session.flush()
        return StrategyRevisionView.model_validate(row)

    async def named_by(
        self,
        conversation_id: UUID,
        *,
        message_id: UUID,
    ) -> StrategyRevisionView | None:
        row = await self.session.scalar(
            select(StrategyRevision)
            .where(
                StrategyRevision.conversation_id == conversation_id,
                StrategyRevision.message_id == message_id,
            )
            .order_by(desc(StrategyRevision.id))
            .limit(1),
        )
        return None if row is None else StrategyRevisionView.model_validate(row)

    async def before_the_turn(
        self,
        conversation_id: UUID,
        *,
        message_id: UUID,
    ) -> StrategyRevisionView | None:
        first = await self.session.scalar(
            select(func.min(StrategyRevision.id)).where(
                StrategyRevision.conversation_id == conversation_id,
                StrategyRevision.message_id == message_id,
            ),
        )
        if first is None:
            return await self.latest(conversation_id)
        row = await self.session.scalar(
            select(StrategyRevision)
            .where(
                StrategyRevision.conversation_id == conversation_id,
                StrategyRevision.id < first,
            )
            .order_by(desc(StrategyRevision.id))
            .limit(1),
        )
        return None if row is None else StrategyRevisionView.model_validate(row)

    async def keep_root_genes(self, revision_row_id: int, genes: RootGenes) -> None:
        await self.session.execute(
            update(StrategyRevision)
            .where(StrategyRevision.id == revision_row_id)
            .values(root_genes=genes.model_dump(mode="json"))
        )

    async def latest(self, conversation_id: UUID) -> StrategyRevisionView | None:
        row = await self.session.scalar(
            select(StrategyRevision)
            .where(StrategyRevision.conversation_id == conversation_id)
            .order_by(desc(StrategyRevision.id))
            .limit(1),
        )
        return None if row is None else StrategyRevisionView.model_validate(row)

    async def before_the_last_change(
        self, conversation_id: UUID
    ) -> StrategyRevisionView | None:
        """The snapshot the thread held before the change that reached its tree.

        The change is the turn, or the write outside a turn, that wrote the oldest
        snapshot of the newest run holding the current tree; the result is the
        last snapshot written before any snapshot of that change.
        """
        rows = (
            await self.session.execute(
                select(
                    StrategyRevision.id,
                    StrategyRevision.revision,
                    StrategyRevision.message_id,
                )
                .where(StrategyRevision.conversation_id == conversation_id)
                .order_by(desc(StrategyRevision.id))
            )
        ).all()
        if not rows:
            return None
        reached = rows[0]
        for row in rows:
            if row.revision != rows[0].revision:
                break
            reached = row
        change = [
            row.id
            for row in rows
            if row.id == reached.id
            or (reached.message_id is not None and row.message_id == reached.message_id)
        ]
        found = await self.session.scalar(
            select(StrategyRevision)
            .where(
                StrategyRevision.conversation_id == conversation_id,
                StrategyRevision.id < min(change),
            )
            .order_by(desc(StrategyRevision.id))
            .limit(1),
        )
        return None if found is None else StrategyRevisionView.model_validate(found)

    async def newest(
        self,
        conversation_id: UUID,
        *,
        limit: int,
    ) -> list[StrategyRevisionView]:
        """The thread's most recent snapshots, newest first."""
        rows = await self.session.scalars(
            select(StrategyRevision)
            .where(StrategyRevision.conversation_id == conversation_id)
            .order_by(desc(StrategyRevision.id))
            .limit(limit),
        )
        return [StrategyRevisionView.model_validate(row) for row in rows]

    async def at_or_before(
        self,
        conversation_id: UUID,
        moment: datetime,
    ) -> StrategyRevisionView | None:
        """The newest snapshot written no later than ``moment``."""
        row = await self.session.scalar(
            select(StrategyRevision)
            .where(
                StrategyRevision.conversation_id == conversation_id,
                StrategyRevision.created_at <= moment,
            )
            .order_by(desc(StrategyRevision.created_at), desc(StrategyRevision.id))
            .limit(1),
        )
        return None if row is None else StrategyRevisionView.model_validate(row)

    async def has_any(self, conversation_id: UUID) -> bool:
        found = await self.session.scalar(
            select(StrategyRevision.id)
            .where(StrategyRevision.conversation_id == conversation_id)
            .limit(1),
        )
        return found is not None

    async def delete_newer_than(
        self,
        conversation_id: UUID,
        *,
        revision_row_id: int | None,
    ) -> int:
        """Drop the snapshots a truncation disowns. ``None`` drops them all."""
        stmt = delete(StrategyRevision).where(
            StrategyRevision.conversation_id == conversation_id,
        )
        if revision_row_id is not None:
            stmt = stmt.where(StrategyRevision.id > revision_row_id)
        return rows_changed(await self.session.execute(stmt))

    async def delete_at_or_after(
        self,
        conversation_id: UUID,
        *,
        moment: datetime,
    ) -> int:
        return rows_changed(
            await self.session.execute(
                delete(StrategyRevision).where(
                    StrategyRevision.conversation_id == conversation_id,
                    StrategyRevision.created_at >= moment,
                ),
            ),
        )

    async def copy_prefix(
        self,
        *,
        source_conversation_id: UUID,
        target_conversation_id: UUID,
        cutoff: datetime | None,
        message_id_map: dict[str, str],
    ) -> None:
        """Copy the snapshots a fork's prefix produced, under the fork's ids.

        A fork never owned the WDK strategy of its source, so the copies keep
        the plan and drop every WDK id.
        """
        stmt = select(StrategyRevision).where(
            StrategyRevision.conversation_id == source_conversation_id,
        )
        if cutoff is not None:
            stmt = stmt.where(StrategyRevision.created_at < cutoff)
        rows = (
            (await self.session.execute(stmt.order_by(StrategyRevision.id)))
            .scalars()
            .all()
        )
        for src in rows:
            mapped = (
                message_id_map.get(str(src.message_id))
                if src.message_id is not None
                else None
            )
            self.session.add(
                StrategyRevision(
                    conversation_id=target_conversation_id,
                    revision=src.revision,
                    record_type=src.record_type,
                    strategy_ast=without_wdk_ids(src.strategy_ast),
                    step_count=src.step_count,
                    wdk_strategy_id=None,
                    wdk_strategy_created_here=False,
                    is_saved=False,
                    name=src.name,
                    message_id=UUID(mapped) if mapped is not None else None,
                    created_at=src.created_at,
                ),
            )
        await self.session.flush()
