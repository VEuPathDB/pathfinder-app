from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from assistant_core.graph.thread_history import RunMessagesTap, advanced_history
from assistant_core.graph.turn_state import (
    ParkedCall,
    PendingApproval,
    PendingDurableCall,
)
from assistant_core.platform.db import DBSessionFactory
from pydantic_ai.messages import ModelMessage
from pydantic_ai.tools import DeferredToolRequests

from strategist.ai.capabilities.metering import (
    ModelSpend,
    SpendMeter,
    charge_spend,
    spent_allowance,
)
from strategist.ai.graph._lead_capture import (
    LeadRunCapture,
    emit_lead_usage,
    show_turn_total,
)
from strategist.ai.graph._lead_stops import RunStop
from strategist.ai.graph.state import PipelineState


@dataclass
class ExploreRun:
    stored: str = ""
    resumed: ParkedCall | None = None
    output: str | DeferredToolRequests | None = None
    parked: PendingApproval | PendingDurableCall | None = None
    stop: RunStop | None = None
    capture: LeadRunCapture = field(default_factory=LeadRunCapture)
    tap: RunMessagesTap = field(default_factory=RunMessagesTap)
    result_messages: list[ModelMessage] | None = None

    def answered(self) -> str | None:
        return self.output if isinstance(self.output, str) and self.output else None

    def history_delta(self, *, cancelled: bool = False) -> dict[str, str]:
        messages = (
            self.tap.messages if self.result_messages is None else self.result_messages
        )
        if not messages:
            return {}
        stop = None if cancelled else self.stop
        kept = advanced_history(
            self.stored,
            messages,
            resumed=self.resumed,
            stopped=cancelled
            or self.parked is not None
            or (stop is not None and stop.resumable),
            note=None if stop is None else stop.note,
        )
        return {"thread_messages_json": kept}


def turn_meter(
    state: PipelineState,
    session_factory: DBSessionFactory,
    writer: Any,
    capture: LeadRunCapture,
) -> SpendMeter:
    async def _charge(spent: Sequence[ModelSpend]) -> bool:
        emit_lead_usage(writer, capture, meter.tokens, str(meter.cost_usd))
        held = await charge_spend(session_factory, user_id=state.user_id, spent=spent)
        if held:
            show_turn_total(state, meter, writer)
        return held

    meter = SpendMeter(
        on_charge=_charge,
        allowance=spent_allowance(session_factory, user_id=state.user_id),
    )
    return meter


__all__ = ["ExploreRun", "turn_meter"]
