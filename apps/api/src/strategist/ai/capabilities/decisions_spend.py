from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from contextlib import asynccontextmanager, contextmanager
from contextvars import ContextVar
from decimal import Decimal
from uuid import UUID

import httpx
from assistant_core.cost import cost_for_run
from assistant_core.platform.db import DBSessionFactory
from assistant_core.platform.types import PaidBy
from openai import APIError, APIStatusError
from pydantic_ai.usage import RunUsage
from veupathdb_mcp.catalog import (
    DecisionRequest,
    DecisionResponse,
    DecisionsTransport,
    DecisionUsage,
    decide,
    use_decisions_transport,
)

from strategist.ai.scripted import scripted
from strategist.domain.provider_keys import provider_of
from strategist.platform.config import get_settings
from strategist.platform.errors import ProviderKeyError
from strategist.platform.model_keys import (
    deployment_provider,
    is_mock_deployment,
    keyed_provider,
)
from strategist.services.turn_payment import spent_deployment_budget

DECISIONS_MODEL = "openai:gpt-6-luna"

type DecisionsSpendSink = Callable[[int, Decimal, PaidBy], None]

_sink: ContextVar[DecisionsSpendSink | None] = ContextVar(
    "decisions_spend_sink", default=None
)


_on_the_deployment: ContextVar[bool] = ContextVar(
    "decisions_on_the_deployment", default=False
)


@contextmanager
def decisions_on_the_deployment() -> Iterator[None]:
    token = _on_the_deployment.set(True)
    try:
        yield
    finally:
        _on_the_deployment.reset(token)


def the_deployment_decides() -> bool:
    return provider_of(DECISIONS_MODEL) in get_settings().deployment_providers


async def the_deployments_decisions(
    session_factory: DBSessionFactory, user_id: UUID, *, purpose: str
) -> DecisionsTransport | None:
    if not the_deployment_decides():
        return None
    async with session_factory() as session:
        if await spent_deployment_budget(session, user_id) is not None:
            return None

    async def ask(request: DecisionRequest) -> DecisionResponse | None:
        with decisions_on_the_deployment():
            return await decide(request, purpose=purpose)

    return ask


async def answered_within(
    request: DecisionRequest, ask: DecisionsTransport, seconds: float
) -> DecisionResponse | None:
    try:
        async with asyncio.timeout(seconds):
            return await ask(request)
    except TimeoutError, ProviderKeyError:
        return None


@contextmanager
def decisions_spend_to(sink: DecisionsSpendSink) -> Iterator[None]:
    token = _sink.set(sink)
    try:
        yield
    finally:
        _sink.reset(token)


@asynccontextmanager
async def spend_charged_on_exit(
    sink: DecisionsSpendSink, charge: Callable[[], Awaitable[None]]
) -> AsyncIterator[None]:
    with decisions_spend_to(sink):
        try:
            yield
        finally:
            await charge()


def decision_cost(usage: DecisionUsage) -> Decimal:
    provider_name, model_name = DECISIONS_MODEL.split(":", 1)
    return cost_for_run(
        usage=RunUsage(
            input_tokens=usage.input_tokens,
            cache_read_tokens=usage.cached_tokens,
            cache_write_tokens=usage.cache_write_tokens,
        ),
        model_name=model_name,
        provider_name=provider_name,
        provider_url=None,
    )


class DecisionsRefusedError(httpx.HTTPError):
    def __init__(self, status: int) -> None:
        super().__init__(f"Decisions answered {status}")


class DecisionsUnansweredError(httpx.HTTPError):
    def __init__(self) -> None:
        super().__init__("Decisions did not answer")


async def send_decision(request: DecisionRequest) -> DecisionResponse:
    provider, paid_by = (
        (deployment_provider(DECISIONS_MODEL), PaidBy.DEPLOYMENT)
        if _on_the_deployment.get()
        else keyed_provider(DECISIONS_MODEL)
    )
    try:
        async with asyncio.timeout(get_settings().decisions_timeout_seconds):
            raw = await provider.client.post(
                "/decisions",
                cast_to=httpx.Response,
                body=request.model_dump(mode="json"),
            )
    except APIStatusError as refused:
        raise DecisionsRefusedError(refused.status_code) from None
    except APIError, TimeoutError:
        raise DecisionsUnansweredError from None
    response = DecisionResponse.model_validate_json(raw.content)
    sink = _sink.get()
    if sink is not None:
        sink(response.usage.input_tokens, decision_cost(response.usage), paid_by)
    return response


def install_decisions_transport() -> None:
    use_decisions_transport(
        scripted().decisions if is_mock_deployment() else send_decision
    )


__all__ = [
    "DECISIONS_MODEL",
    "DecisionsRefusedError",
    "DecisionsUnansweredError",
    "answered_within",
    "decision_cost",
    "decisions_on_the_deployment",
    "decisions_spend_to",
    "install_decisions_transport",
    "send_decision",
    "spend_charged_on_exit",
    "the_deployment_decides",
    "the_deployments_decisions",
]
