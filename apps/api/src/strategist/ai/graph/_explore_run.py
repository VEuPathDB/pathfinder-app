from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from assistant_core.graph.thread_history import RunMessagesTap
from assistant_core.graph.turn_state import PendingApproval, PendingDurableCall
from assistant_core.platform.db import DBSessionFactory
from pydantic_ai.messages import ModelMessage
from pydantic_ai.tools import DeferredToolRequests

from strategist.ai.capabilities.metering import (
    ModelSpend,
    SpendMeter,
    charge_spend,
    spent_allowance,
)
from strategist.ai.graph._explore_turn import history_delta
from strategist.ai.graph._lead_capture import LeadRunCapture, show_turn_total
from strategist.ai.graph._lead_stops import RunStop
from strategist.ai.graph.state import PipelineState


@dataclass
class ExploreRun:
    output: str | DeferredToolRequests | None = None
    parked: PendingApproval | PendingDurableCall | None = None
    stop: RunStop | None = None
    capture: LeadRunCapture = field(default_factory=LeadRunCapture)
    tap: RunMessagesTap = field(default_factory=RunMessagesTap)
    result_messages: list[ModelMessage] | None = None

    def answered(self) -> str | None:
        return self.output if isinstance(self.output, str) and self.output else None

    def history(self) -> list[ModelMessage] | None:
        if self.parked is not None:
            return None
        if self.result_messages is not None:
            return self.result_messages
        return self.tap.messages or None

    def history_delta(self) -> dict[str, str]:
        stop = self.stop
        if stop is None:
            return history_delta(self.history(), stopped=False)
        return history_delta(self.history(), stopped=stop.resumable, note=stop.note)


def turn_meter(
    state: PipelineState, session_factory: DBSessionFactory, writer: Any
) -> SpendMeter:
    async def _charge(spent: Sequence[ModelSpend]) -> bool:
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
