from __future__ import annotations

import asyncio
from typing import Final, Literal

from assistant_core.graph.emit import emit_chunk
from langgraph.config import get_stream_writer
from langgraph.runtime import Runtime
from langgraph.types import Command
from veupathdb_mcp.catalog import DecisionsTransport

from strategist.ai.capabilities.decisions_spend import the_deployment_decides
from strategist.ai.capabilities.metering import (
    SpendMeter,
    charge_spend,
    spend_charged_on_exit,
)
from strategist.ai.graph._lead_capture import turn_with_spend
from strategist.ai.graph._lead_model import lead_model_id
from strategist.ai.graph._lead_reading import read_ahead, read_the_flags
from strategist.ai.graph.read_ahead import ReadAhead
from strategist.ai.graph.rebuild import rebuilt_state
from strategist.ai.graph.runtime import Context
from strategist.ai.graph.state import PipelineState
from strategist.ai.graph.stream_events import turn_route_event
from strategist.ai.graph.turn_route import (
    ask_the_service,
    decided_route,
    route_request_for,
)
from strategist.ai.lead.lead_agent import LEAD_MODEL
from strategist.ai.scripted import scripted
from strategist.domain.modes import (
    EXPLORE_PHASE,
    READINGS_PHASE,
    BuildAgent,
    TurnRoute,
    route_of_parked_phase,
)
from strategist.platform.model_keys import is_mock_deployment
from strategist.services.turn_payment import spent_deployment_budget

type _Agent = Literal["lead", "explore", "single"]

_AGENT_OF: Final[dict[tuple[TurnRoute, BuildAgent], _Agent]] = {
    ("build", "pipeline"): "lead",
    ("build", "single"): "single",
    ("explore", "pipeline"): "explore",
    ("explore", "single"): "explore",
}
_NEW_TURN: Final = frozenset({EXPLORE_PHASE, READINGS_PHASE})


def parked_route(state: PipelineState) -> TurnRoute | None:
    durable = state.pending_durable_call
    if durable is not None and state.carries_durable_answer:
        return route_of_parked_phase(durable.phase)
    card = state.pending_approval
    if card is None:
        return None
    if card.tool_call_id in state.approval_responses or card.phase not in _NEW_TURN:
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


async def _read_beside_the_route(
    state: PipelineState,
    handed: PipelineState,
    runtime: Runtime[Context],
    meter: SpendMeter,
) -> tuple[TurnRoute, ReadAhead | None]:
    context = runtime.context
    model_id = lead_model_id(
        model_override=context.phase_models.get("lead"), compile_time=LEAD_MODEL
    )
    flags = asyncio.create_task(read_the_flags(handed, context))
    reading = asyncio.create_task(
        read_ahead(handed, context, model_id=model_id, meter=meter)
    )
    try:
        route = await _decided_route(state, runtime)
        if route == "explore":
            return route, await flags
        await asyncio.wait([reading])
        return route, None if reading.exception() is not None else reading.result()
    finally:
        for task in (flags, reading):
            task.cancel()
        await asyncio.gather(flags, reading, return_exceptions=True)


async def _flags_beside_the_route(
    state: PipelineState, handed: PipelineState, runtime: Runtime[Context]
) -> tuple[TurnRoute, ReadAhead]:
    flags = asyncio.create_task(read_the_flags(handed, runtime.context))
    try:
        route: TurnRoute = (
            "build" if state.mode == "build" else await _decided_route(state, runtime)
        )
        return route, await flags
    finally:
        flags.cancel()
        await asyncio.gather(flags, return_exceptions=True)


async def _routed(
    state: PipelineState,
    handed: PipelineState,
    runtime: Runtime[Context],
    meter: SpendMeter,
) -> tuple[TurnRoute, ReadAhead | None]:
    if not state.user_prompt:
        return ("explore" if state.mode == "explore" else "build"), None
    if state.mode == "explore":
        return "explore", await read_the_flags(handed, runtime.context)
    if runtime.context.build_agent == "single":
        return await _flags_beside_the_route(state, handed, runtime)
    if state.mode == "build":
        return "build", None
    return await _read_beside_the_route(state, handed, runtime, meter)


async def route_turn_node(
    state: PipelineState, runtime: Runtime[Context]
) -> Command[Literal["lead", "explore", "single", "apply_row"]]:
    build_agent = runtime.context.build_agent
    parked = parked_route(state)
    if parked is not None:
        return Command(
            goto=_AGENT_OF[parked, build_agent],
            update={"mode": parked},
        )
    writer = get_stream_writer()
    if build_agent == "single" and state.clicked_row_id is not None:
        emit_chunk(writer, turn_route_event("build"))
        return Command(
            goto="apply_row",
            update={
                "mode": "build",
                "pending_approval": None,
                "domain": rebuilt_state(state).domain,
            },
        )
    meter = SpendMeter()
    handed = rebuilt_state(state).model_copy(update={"pending_approval": None})

    async def charge() -> None:
        await charge_spend(
            runtime.context.db_session_factory,
            user_id=state.user_id,
            spent=meter.spent,
        )

    async with spend_charged_on_exit(meter.absorb, charge):
        route, read = await _routed(state, handed, runtime, meter)
    handed.turn_markers.read_ahead = read
    emit_chunk(writer, turn_route_event(route))
    totals = turn_with_spend(state, meter, writer)
    return Command(
        goto=_AGENT_OF[route, build_agent],
        update={
            "mode": route,
            "pending_approval": None,
            "domain": handed.domain,
            "turn_total_tokens": totals.turn_total_tokens,
            "turn_total_cost_usd": totals.turn_total_cost_usd,
        },
    )
