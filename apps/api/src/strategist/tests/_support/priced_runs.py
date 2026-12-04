from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal
from typing import Any
from uuid import uuid4

import pytest
from assistant_core import quota
from assistant_core.platform.types import PaidBy
from pydantic_ai import Agent
from pydantic_ai.messages import (
    ModelMessage,
    ModelResponse,
    TextPart,
    ToolCallPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.usage import RequestUsage
from sqlalchemy.ext.asyncio import AsyncSession

from strategist.ai.capabilities.metering import SpendMeter, charge_spend
from strategist.tests._support.database import detached_session


def priced(usage: RequestUsage, model_id: str, provider_url: str) -> RequestUsage:
    provider, _, name = model_id.partition(":")
    response = ModelResponse(
        parts=[TextPart("ok")],
        usage=usage,
        model_name=name,
        provider_name=provider,
        provider_url=provider_url,
    )
    usage.cost = response.cost().total_price
    return usage


async def metered_run(model_id: str, requests: Sequence[RequestUsage]) -> SpendMeter:
    remaining = list(requests)

    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        del messages, info
        usage = remaining.pop(0)
        if remaining:
            return ModelResponse(
                parts=[ToolCallPart(tool_name="noop", args={})], usage=usage
            )
        return ModelResponse(parts=[TextPart("done")], usage=usage)

    meter = SpendMeter()
    agent = Agent(FunctionModel(answer), capabilities=[meter.on(model_id)])

    @agent.tool_plain
    def noop() -> str:
        return "ok"

    await agent.run("go")
    return meter


async def charged(
    monkeypatch: pytest.MonkeyPatch, meter: SpendMeter
) -> list[tuple[int, Decimal, PaidBy]]:
    seen: list[tuple[int, Decimal, PaidBy]] = []

    async def accumulate(
        session: AsyncSession,
        *,
        user_id: Any,
        tokens: int,
        cost_usd: Decimal,
        paid_by: PaidBy,
    ) -> None:
        del session, user_id
        seen.append((tokens, cost_usd, paid_by))

    monkeypatch.setattr(quota, "accumulate", accumulate)
    await charge_spend(detached_session, user_id=uuid4(), spent=meter.spent)
    return seen
