from __future__ import annotations

from uuid import UUID

from strategist.ai.graph.runtime import Context
from strategist.ai.graph.turn_records import TurnMarkers
from strategist.domain.last_change import LastChange
from strategist.services.strategies.revision_ops import last_change


async def read_the_last_change(
    context: Context, conversation_id: UUID
) -> LastChange | None:
    async with context.db_session_factory() as db:
        return await last_change(db, conversation_id=conversation_id)


async def record_the_strategy_found(
    markers: TurnMarkers, context: Context, conversation_id: UUID
) -> None:
    if markers.change_at_arrival is not None:
        return
    session = context.strategy_session
    graph = session.get_graph(None)
    change = await read_the_last_change(context, conversation_id)
    markers.record_arrival(
        None if graph is None else graph.primary_root_id(),
        {} if session.sync_state is None else session.sync_state.step_counts,
    )
    markers.record_change_at_arrival(
        None if graph is None else graph.to_strategy_ast(sync_state=session.sync_state),
        change,
    )
