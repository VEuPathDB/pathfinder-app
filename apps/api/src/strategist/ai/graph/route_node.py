from __future__ import annotations

import asyncio
from typing import Any, Final, Literal

from assistant_core.graph.emit import emit_chunk
from langgraph.config import get_stream_writer
from langgraph.runtime import Runtime
from langgraph.types import Command, StreamWriter
from veupathdb_mcp.catalog import DecisionsTransport

from strategist.ai.capabilities.decisions_spend import the_deployment_decides
from strategist.ai.capabilities.metering import (
    SpendMeter,
    charge_spend,
    spend_charged_on_exit,
)
from strategist.ai.graph._lead_capture import turn_with_spend
from strategist.ai.graph.off_topic import read_off_topic
from strategist.ai.graph.rebuild import rebuilt_state
from strategist.ai.graph.runtime import Context
from strategist.ai.graph.state import PipelineState
from strategist.ai.graph.stream_events import turn_route_event
from strategist.ai.graph.turn_route import (
    ask_the_service,
    decided_route,
    route_request_for,
)
from strategist.ai.scripted import scripted
from strategist.domain.modes import (
    EXPLORE_PHASE,
    TurnRoute,
    route_of_parked_phase,
)
from strategist.platform.model_keys import is_mock_deployment
from strategist.services.turn_payment import spent_deployment_budget

_AGENT_OF: Final[dict[TurnRoute, Literal["explore", "single"]]] = {
    "build": "single",
    "explore": "explore",
}


def parked_route(state: PipelineState) -> TurnRoute | None:
    durable = state.pending_durable_call
    if durable is not None and state.carries_durable_answer:
        return route_of_parked_phase(durable.phase)
    card = state.pending_approval
    if card is None:
        return None
    if card.tool_call_id in state.approval_responses or card.phase != EXPLORE_PHASE:
        return route_of_parked_phase(card.phase)
    return None


async def _service(
    state: PipelineState, runtime: Runtime[Context]
) -> DecisionsTransport | None:
    if not the_deployment_decides():
        return None
    async with runtime.context.db_session_factory() as session:
        spent = await spent_deployment_budget(session, state.user_id)
    return ask_the_service if spent is None else None


async def _decided_route(state: PipelineState, runtime: Runtime[Context]) -> TurnRoute:
    ask = (
        scripted().route(state.user_prompt)
        if is_mock_deployment()
        else await _service(state, runtime)
    )
    if ask is None:
        return "explore"
    request = route_request_for(state, runtime.context.strategy_session)
    return await decided_route(request, ask)


async def _flags_beside_the_route(
    state: PipelineState, handed: PipelineState, runtime: Runtime[Context]
) -> tuple[TurnRoute, bool]:
    flags = asyncio.create_task(read_off_topic(handed, runtime.context))
    try:
        route: TurnRoute = (
            "build" if state.mode == "build" else await _decided_route(state, runtime)
        )
        return route, await flags
    finally:
        flags.cancel()
        await asyncio.gather(flags, return_exceptions=True)


async def _routed(
    state: PipelineState, handed: PipelineState, runtime: Runtime[Context]
) -> tuple[TurnRoute, bool]:
    if not state.user_prompt:
        return ("explore" if state.mode == "explore" else "build"), False
    if state.mode == "explore":
        return "explore", await read_off_topic(handed, runtime.context)
    return await _flags_beside_the_route(state, handed, runtime)


def _clicked_row(
    state: PipelineState, row_id: str, writer: StreamWriter
) -> Command[Literal["explore", "single", "apply_row"]] | None:
    domain = rebuilt_state(state).domain
    row = domain.follow_ups.open(row_id)
    if row is None:
        return None
    route = row.route
    emit_chunk(writer, turn_route_event(route))
    update: dict[str, Any] = {"mode": route, "pending_approval": None, "domain": domain}
    if route == "build":
        return Command(goto="apply_row", update=update)
    domain.follow_ups = domain.follow_ups.without(row_id)
    return Command(goto="explore", update={**update, "clicked_row": None})


async def route_turn_node(
    state: PipelineState, runtime: Runtime[Context]
) -> Command[Literal["explore", "single", "apply_row"]]:
    parked = parked_route(state)
    if parked is not None:
        return Command(goto=_AGENT_OF[parked], update={"mode": parked})
    writer = get_stream_writer()
    clicked = state.clicked_row_id
    picked = None if clicked is None else _clicked_row(state, clicked, writer)
    if picked is not None:
        return picked
    meter = SpendMeter()
    handed = rebuilt_state(state).model_copy(update={"pending_approval": None})

    async def charge() -> None:
        await charge_spend(
            runtime.context.db_session_factory,
            user_id=state.user_id,
            spent=meter.spent,
        )

    async with spend_charged_on_exit(meter.absorb, charge):
        route, off_topic = await _routed(state, handed, runtime)
    handed.turn_markers.off_topic = off_topic
    emit_chunk(writer, turn_route_event(route))
    totals = turn_with_spend(state, meter, writer)
    return Command(
        goto=_AGENT_OF[route],
        update={
            "mode": route,
            "pending_approval": None,
            "domain": handed.domain,
            "turn_total_tokens": totals.turn_total_tokens,
            "turn_total_cost_usd": totals.turn_total_cost_usd,
            **({} if clicked is None else {"clicked_row": None}),
        },
    )
