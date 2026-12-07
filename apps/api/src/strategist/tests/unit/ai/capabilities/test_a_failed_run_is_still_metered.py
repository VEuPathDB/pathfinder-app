"""A run is metered per model request, a run that fails included."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from assistant_core.platform.types import PaidBy
from pydantic import SecretStr
from pydantic_ai import Agent
from pydantic_ai.exceptions import UnexpectedModelBehavior
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from strategist.ai.capabilities.metering import (
    ModelSpend,
    MonthlyAllowanceSpent,
    SpendMeter,
)
from strategist.domain.provider_keys import ProviderKeyring
from strategist.platform.model_keys import attach_keyring
from strategist.tests._support.models import DEFAULT_MODEL

_RESETS = datetime(2027, 1, 1, tzinfo=UTC)


def _answers_prose(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
    del messages, info
    return ModelResponse(parts=[TextPart(content="not a number")])


async def test_a_run_whose_output_never_validates_is_recorded() -> None:
    meter = SpendMeter()
    agent = Agent(
        FunctionModel(_answers_prose),
        output_type=int,
        retries=0,
        capabilities=[meter.on(DEFAULT_MODEL)],
    )

    with pytest.raises(UnexpectedModelBehavior):
        await agent.run("how many kinases")

    assert meter.spent == [
        ModelSpend(tokens=56, cost_usd=Decimal(0), paid_by=PaidBy.DEPLOYMENT)
    ]


class _ThreeRequests:
    def __init__(self) -> None:
        self.requests = 0

    def answer(self, messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        del messages, info
        self.requests += 1
        if self.requests < 3:
            return ModelResponse(parts=[ToolCallPart("noop", {})])
        return ModelResponse(parts=[TextPart("done")])

    def agent(self, meter: SpendMeter) -> Agent[None, str]:
        agent = Agent(
            FunctionModel(self.answer), capabilities=[meter.on(DEFAULT_MODEL)]
        )

        @agent.tool_plain
        def noop() -> str:
            return "ok"

        return agent


async def test_each_request_is_recorded() -> None:
    meter = SpendMeter()

    result = await _ThreeRequests().agent(meter).run("go")

    assert len(meter.spent) == 3
    assert all(spend.tokens > 0 for spend in meter.spent)
    assert meter.tokens == result.usage.total_tokens


async def test_each_request_is_charged_as_it_is_recorded() -> None:
    charged: list[list[int]] = []

    async def charge(spent: Sequence[ModelSpend]) -> None:
        charged.append([spend.tokens for spend in spent])

    meter = SpendMeter(on_charge=charge)
    model = _ThreeRequests()

    await model.agent(meter).run("go")
    await meter.charge()

    assert charged == [[spend.tokens] for spend in meter.spent]


async def test_spend_beside_the_requests_is_charged_once() -> None:
    charged: list[int] = []

    async def charge(spent: Sequence[ModelSpend]) -> None:
        charged.extend(spend.tokens for spend in spent)

    meter = SpendMeter(on_charge=charge)
    meter.absorb(64, Decimal("0.001"), PaidBy.DEPLOYMENT)

    await meter.charge()
    await meter.charge()

    assert charged == [64]


async def test_a_spent_allowance_refuses_the_request_before_the_model() -> None:
    asked: list[str] = []

    async def spent(model_id: str) -> datetime | None:
        asked.append(model_id)
        return _RESETS

    meter = SpendMeter(allowance=spent)
    model = _ThreeRequests()

    with pytest.raises(MonthlyAllowanceSpent) as stopped:
        await model.agent(meter).run("go")

    assert (model.requests, stopped.value.resets_at, asked) == (
        0,
        _RESETS,
        [DEFAULT_MODEL],
    )


async def test_a_model_outside_the_catalog_never_reads_the_allowance() -> None:
    async def spent(model_id: str) -> datetime | None:
        raise AssertionError(model_id)

    meter = SpendMeter(allowance=spent)
    agent = Agent(
        FunctionModel(_answers_prose), capabilities=[meter.on("function:played")]
    )

    result = await agent.run("go")

    assert result.output == "not a number"


async def test_a_run_on_the_researchers_key_never_reads_the_allowance() -> None:
    async def spent(model_id: str) -> datetime | None:
        raise AssertionError(model_id)

    meter = SpendMeter(allowance=spent)
    model = _ThreeRequests()
    keyring = ProviderKeyring(active={"openai": SecretStr("sk-own")})

    with attach_keyring(keyring):
        result = await model.agent(meter).run("go")

    assert (result.output, {s.paid_by for s in meter.spent}) == ("done", {PaidBy.USER})
