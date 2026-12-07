from __future__ import annotations

from http import HTTPStatus
from typing import Any, Literal

from assistant_core.graph.emit import emit_chunk
from assistant_core.platform.logging import get_logger
from langgraph.config import get_stream_writer
from langgraph.runtime import Runtime
from langgraph.types import Command
from pydantic_ai import ModelRetry
from pydantic_ai.ui.vercel_ai.request_types import TextUIPart
from veupathdb.eda import EdaError
from veupathdb.errors import VEuPathDBError

from strategist.ai.graph.arrival import record_the_strategy_found
from strategist.ai.graph.runtime import Context
from strategist.ai.graph.state import PipelineState
from strategist.ai.graph.turn_node import turn_node
from strategist.ai.graph.turn_records import TurnMarkers
from strategist.ai.single.row_writes import apply_the_row
from strategist.ai.tools.standalone.analysis_offer import offered_step
from strategist.ai.tools.standalone.stream_parts import graph_snapshot_chunk
from strategist.ai.tools.toolsets._strategy_writes import record_writes_since
from strategist.domain.follow_ups import (
    ANALYSIS_CHANGED,
    ANALYSIS_UNREADABLE,
    SITE_NOT_READ,
    STALE,
    FollowUpRow,
    RowOutcome,
)
from strategist.domain.strategy.reading_plan import OfferedReading
from strategist.domain.strategy.session import StrategyGraph
from strategist.services.eda.gene_subset import NoGeneSubsetError
from strategist.services.strategies.context import StrategyMutationContext
from strategist.services.strategies.thread_site_read import (
    read_the_site_into_the_thread,
)
from strategist.services.strategies.written import written_strategy

logger = get_logger(__name__)


async def _read_graph(
    row: FollowUpRow, state: PipelineState, context: Context, markers: TurnMarkers
) -> StrategyGraph | RowOutcome:
    session = context.strategy_session
    read = await read_the_site_into_the_thread(
        session=session,
        conversation_id=state.conversation_id,
        db_session_factory=context.db_session_factory,
    )
    if read.not_read is not None:
        return RowOutcome.refused(row, SITE_NOT_READ)
    await record_the_strategy_found(markers, context, state.conversation_id)
    graph = session.get_graph(None)
    if graph is None:
        return RowOutcome.refused(row, "the conversation holds no strategy")
    return graph


def _unread(failure: Exception) -> str:
    match failure:
        case EdaError(status=status) if (
            HTTPStatus.BAD_REQUEST <= status < HTTPStatus.INTERNAL_SERVER_ERROR
        ):
            return ANALYSIS_UNREADABLE
        case _:
            logger.warning("The open analysis was not read", error=str(failure))
            return SITE_NOT_READ


async def _cut_refusal(offered: OfferedReading, state: PipelineState) -> str | None:
    held = offered.analysis_cut
    if held is None:
        return None
    try:
        step = await offered_step(state.conversation_id, held.volcano)
    except NoGeneSubsetError as refused:
        return refused.retry
    except ModelRetry as refused:
        return refused.message
    except (VEuPathDBError, OSError, RuntimeError) as unread:
        return _unread(unread)
    return ANALYSIS_CHANGED if offered.changed_cut(step.cut) else None


async def _picked(
    row: FollowUpRow, state: PipelineState, context: Context, markers: TurnMarkers
) -> None:
    offered = state.domain.picked_offer(row.reading)
    refusal = None if offered is None else await _cut_refusal(offered, state)
    if refusal is not None:
        markers.row_outcome = RowOutcome.refused(row, refusal)
        return
    if row.operator is None:
        markers.picked_reading = row.reading
        return
    match await _read_graph(row, state, context, markers):
        case RowOutcome() as refused:
            markers.row_outcome = refused
        case graph if row.stale_onto(graph.steps, graph.primary_root_id()):
            markers.row_outcome = RowOutcome.refused(row, STALE)
        case _:
            markers.picked_reading = row.reading


async def _outcome(
    row: FollowUpRow, state: PipelineState, context: Context, markers: TurnMarkers
) -> RowOutcome:
    session = context.strategy_session
    match await _read_graph(row, state, context, markers):
        case RowOutcome() as refused:
            return refused
        case graph:
            pass
    deps = StrategyMutationContext(
        site_id=session.site_id,
        strategy_session=session,
        conversation_id=state.conversation_id,
        db_session_factory=context.db_session_factory,
        user_prompt=state.user_prompt,
    )
    before = written_strategy(session)
    outcome = await apply_the_row(row, graph, deps, state.domain.written_expressions)
    record_writes_since(markers, session, before)
    if outcome.applied:
        emit_chunk(get_stream_writer(), graph_snapshot_chunk(session, graph))
    return outcome


@turn_node
async def apply_row_node(
    state: PipelineState, *, runtime: Runtime[Context]
) -> Command[Literal["single"]]:
    domain = state.domain
    update: dict[str, Any] = {"clicked_row": None, "domain": domain}
    row_id = state.clicked_row_id
    row = None if row_id is None else domain.follow_ups.open(row_id)
    if row is None:
        return Command(goto="single", update=update)
    domain.follow_ups = domain.follow_ups.without(row.id)
    markers = domain.markers_for(state.user_message_id)
    match row.kind:
        case "finish":
            update["user_prompt"] = row.label
            update["user_parts"] = [TextUIPart(text=row.label)]
        case "build":
            await _picked(row, state, runtime.context, markers)
        case _:
            markers.row_outcome = await _outcome(row, state, runtime.context, markers)
    return Command(goto="single", update=update)
