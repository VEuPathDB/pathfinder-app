from __future__ import annotations

from typing import Any, Literal

from langgraph.config import get_stream_writer
from langgraph.runtime import Runtime
from langgraph.types import Command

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
from strategist.domain.modes import (
    EXPLORE_PHASE,
    PLAN_EXECUTE_PHASE,
    TurnRoute,
    route_of_parked_phase,
)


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


def _parked_destination(state: PipelineState) -> Literal["single", "plan_execute"]:
    durable = state.pending_durable_call
    if durable is not None and state.carries_durable_answer:
        return "plan_execute" if durable.phase == PLAN_EXECUTE_PHASE else "single"
    card = state.pending_approval
    if card is not None and card.phase == PLAN_EXECUTE_PHASE:
        return "plan_execute"
    return "single"


def _clicked_row(
    state: PipelineState, row_id: str
) -> Command[Literal["single", "plan_execute", "apply_row"]] | None:
    domain = rebuilt_state(state).domain
    domain.parked_drafts = None
    row = domain.follow_ups.open(row_id)
    if row is None:
        return None
    update: dict[str, Any] = {
        "mode": row.route,
        "pending_approval": None,
        "domain": domain,
    }
    if row.kind == "ask":
        domain.follow_ups = domain.follow_ups.without(row_id)
        return Command(goto="single", update={**update, "clicked_row": None})
    return Command(goto="apply_row", update=update)


async def route_turn_node(
    state: PipelineState, runtime: Runtime[Context]
) -> Command[Literal["single", "plan_execute", "apply_row"]]:
    parked = parked_route(state)
    if parked is not None:
        return Command(goto=_parked_destination(state), update={"mode": parked})
    clicked = state.clicked_row_id
    picked = None if clicked is None else _clicked_row(state, clicked)
    if picked is not None:
        return picked
    writer = get_stream_writer()
    meter = SpendMeter()
    handed = rebuilt_state(state).model_copy(update={"pending_approval": None})
    handed.domain.parked_drafts = None

    async def charge() -> None:
        await charge_spend(
            runtime.context.db_session_factory,
            user_id=state.user_id,
            spent=meter.spent,
        )

    async with spend_charged_on_exit(meter.absorb, charge):
        off_topic = (
            await read_off_topic(handed, runtime.context)
            if state.user_prompt
            else False
        )
    handed.turn_markers.off_topic = off_topic
    totals = turn_with_spend(state, meter, writer)
    destination: Literal["single", "plan_execute"] = (
        "plan_execute" if state.plan_execute and not off_topic else "single"
    )
    return Command(
        goto=destination,
        update={
            "mode": "build",
            "pending_approval": None,
            "domain": handed.domain,
            "turn_total_tokens": totals.turn_total_tokens,
            "turn_total_cost_usd": totals.turn_total_cost_usd,
            **({} if clicked is None else {"clicked_row": None}),
        },
    )
