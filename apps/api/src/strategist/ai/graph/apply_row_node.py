from __future__ import annotations

from typing import Any, Literal

from langgraph.runtime import Runtime
from langgraph.types import Command
from pydantic_ai.ui.vercel_ai.request_types import TextUIPart

from strategist.ai.graph.runtime import Context
from strategist.ai.graph.state import PipelineState
from strategist.ai.single.row_writes import apply_the_row
from strategist.domain.follow_ups import FollowUpRow, RowOutcome
from strategist.services.strategies.context import StrategyMutationContext
from strategist.services.strategies.thread_site_read import (
    read_the_site_into_the_thread,
)


async def _outcome(
    row: FollowUpRow, state: PipelineState, context: Context
) -> RowOutcome:
    session = context.strategy_session
    await read_the_site_into_the_thread(
        session=session,
        conversation_id=state.conversation_id,
        db_session_factory=context.db_session_factory,
    )
    graph = session.get_graph(None)
    if graph is None:
        return RowOutcome.refused(row, "the conversation holds no strategy")
    deps = StrategyMutationContext(
        site_id=session.site_id,
        strategy_session=session,
        conversation_id=state.conversation_id,
        db_session_factory=context.db_session_factory,
        user_prompt=state.user_prompt,
    )
    return await apply_the_row(row, graph, deps)


async def apply_row_node(
    state: PipelineState, runtime: Runtime[Context]
) -> Command[Literal["single"]]:
    domain = state.domain.model_copy(deep=True)
    update: dict[str, Any] = {"clicked_row": None, "domain": domain}
    row_id = state.clicked_row_id
    row = None if row_id is None else domain.follow_ups.open(row_id)
    if row is None:
        return Command(goto="single", update=update)
    domain.follow_ups = domain.follow_ups.without(row.id)
    if row.kind in ("finish", "other"):
        update["user_prompt"] = row.label
        update["user_parts"] = [TextUIPart(text=row.label)]
        return Command(goto="single", update=update)
    outcome = await _outcome(row, state, runtime.context)
    domain.markers_for(state.user_message_id).row_outcome = outcome
    return Command(goto="single", update=update)
