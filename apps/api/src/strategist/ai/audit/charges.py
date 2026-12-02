from __future__ import annotations

from decimal import Decimal
from uuid import UUID

from assistant_core.platform.db import async_session_factory
from pydantic_ai.models import Model
from pydantic_ai.usage import RunUsage

from strategist.ai.capabilities.metering import ModelSpend, RunPricing, charge_spend
from strategist.platform.model_keys import turn_paid_by


async def charge(
    user_id: UUID, tokens: int, cost_usd: Decimal, *, model_id: str
) -> None:
    spend = ModelSpend(tokens=tokens, cost_usd=cost_usd, paid_by=turn_paid_by(model_id))
    await charge_spend(async_session_factory, user_id=user_id, spent=[spend])


async def charge_run(
    user_id: UUID, usage: RunUsage, model: Model, *, model_id: str
) -> None:
    cost = RunPricing.of(model).cost(usage)
    await charge(user_id, usage.total_tokens, cost, model_id=model_id)
