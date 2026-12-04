from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID, uuid4

import pytest
from assistant_core.graph.turn_state import (
    DurableCall,
    PendingApproval,
    PendingDurableCall,
)
from langgraph.runtime import Runtime
from pydantic_ai.ui.vercel_ai.request_types import ToolApprovalResponded
from sqlalchemy.ext.asyncio import AsyncSession
from veupathdb_mcp.catalog import DecisionRequest, DecisionsTransport

from strategist.ai.capabilities.metering import ModelSpend
from strategist.ai.graph import route_node
from strategist.ai.graph.runtime import Context
from strategist.ai.graph.state import PipelineState
from strategist.domain.modes import BuildAgent
from strategist.tests._support.explore_turns import chunks_of
from strategist.tests._support.run_context import turn_runtime


@dataclass
class RouteTurn:
    payloads: list[object] = field(default_factory=list)
    charged: list[tuple[UUID, list[ModelSpend]]] = field(default_factory=list)

    def chunks(self) -> list[dict[str, Any]]:
        return chunks_of(self.payloads)


@pytest.fixture
def turn(monkeypatch: pytest.MonkeyPatch) -> RouteTurn:
    recorded = RouteTurn()

    async def _charge(
        session_factory: object, *, user_id: UUID, spent: Sequence[ModelSpend]
    ) -> None:
        del session_factory
        recorded.charged.append((user_id, list(spent)))

    monkeypatch.setattr(route_node, "charge_spend", _charge)
    monkeypatch.setattr(
        route_node, "get_stream_writer", lambda: recorded.payloads.append
    )
    return recorded


@pytest.fixture
def refusing_decisions(monkeypatch: pytest.MonkeyPatch) -> None:
    async def _refuse(request: DecisionRequest, ask: DecisionsTransport) -> str:
        pytest.fail(f"the router was asked: {request.input[-80:]!r}")

    monkeypatch.setattr(route_node, "decided_route", _refuse)


def state(mode: str = "auto", user_prompt: str = "", **fields: Any) -> PipelineState:
    return PipelineState(
        conversation_id=uuid4(),
        user_id=uuid4(),
        site_id="plasmodb",
        mode=mode,
        user_prompt=user_prompt,
        **fields,
    )


def runtime(build_agent: BuildAgent = "pipeline") -> Runtime[Context]:
    return Runtime(
        context=turn_runtime(db_session_factory=AsyncSession, build_agent=build_agent)
    )


def approval(*, phase: str, tool_name: str = "remember") -> PendingApproval:
    return PendingApproval(
        phase=phase, tool_call_id=f"call-{tool_name}", tool_name=tool_name
    )


def answer(card: PendingApproval) -> dict[str, ToolApprovalResponded]:
    return {card.tool_call_id: ToolApprovalResponded(id="approval-1", approved=True)}


def durable(*, phase: str, task: UUID) -> PendingDurableCall:
    return PendingDurableCall(
        phase=phase,
        tool_call_id="call-pca",
        tool_name="run_eda_dimensionality_reduction",
        durable_calls=[
            DurableCall(
                tool_call_id="call-pca",
                tool_name="run_eda_dimensionality_reduction",
                task_id=task,
                durable_tool_name="run_eda_dimensionality_reduction",
            )
        ],
    )
