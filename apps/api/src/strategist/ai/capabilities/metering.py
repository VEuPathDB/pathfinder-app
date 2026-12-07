"""The price of a model request, the scope that collects what a turn spends, and
the one writer of the usage rows.

Each spend is charged on the row of the key that paid for it.
"""

from __future__ import annotations

import asyncio
from collections.abc import (
    AsyncIterator,
    Awaitable,
    Callable,
    Iterator,
    Sequence,
)
from contextlib import asynccontextmanager, contextmanager
from contextvars import ContextVar
from copy import copy
from dataclasses import dataclass, field, replace
from datetime import datetime
from decimal import Decimal
from functools import partial
from typing import Any
from uuid import UUID

from assistant_core import quota
from assistant_core.cost import cost_for_run
from assistant_core.embeddings.usage import use_embedding_usage_reporter
from assistant_core.platform.db import DBSessionFactory
from assistant_core.platform.logging import get_logger
from assistant_core.platform.types import PaidBy
from pydantic_ai import RunContext
from pydantic_ai.capabilities import AbstractCapability, WrapRunHandler
from pydantic_ai.exceptions import UsageLimitExceeded
from pydantic_ai.messages import ModelResponse
from pydantic_ai.models import AbstractModel, ModelRequestContext
from pydantic_ai.run import AgentRunResult
from pydantic_ai.usage import RunUsage
from sqlalchemy.exc import SQLAlchemyError
from veupathdb_mcp import embeddings

from strategist.platform.model_catalog import get_model_entry
from strategist.platform.model_keys import turn_paid_by
from strategist.services.turn_payment import spent_deployment_budget

logger = get_logger(__name__)

__all__ = [
    "AllowanceRead",
    "ModelSpend",
    "MonthlyAllowanceSpent",
    "RunPricing",
    "SpendMeter",
    "SpendSink",
    "charge_spend",
    "deployment_runs_metered",
    "install_spend_reporters",
    "report_spend",
    "spend_charged_on_exit",
    "spend_charged_to",
    "spend_to",
    "spent_allowance",
]

_EMBEDDING_PROVIDER = "openai"


@dataclass(frozen=True)
class RunPricing:
    model_name: str | None
    provider_name: str | None
    provider_url: str | None

    @classmethod
    def of(cls, model: AbstractModel) -> RunPricing:
        return cls(
            model_name=model.model_name,
            provider_name=model.system,
            provider_url=model.base_url,
        )

    @classmethod
    def of_id(cls, model_id: str) -> RunPricing:
        provider, named, model = model_id.partition(":")
        if not named:
            return cls(
                model_name=model_id or None, provider_name=None, provider_url=None
            )
        return cls(
            model_name=model or None, provider_name=provider or None, provider_url=None
        )

    def cost(self, usage: RunUsage) -> Decimal:
        return cost_for_run(
            usage=usage,
            model_name=self.model_name,
            provider_name=self.provider_name,
            provider_url=self.provider_url,
        )


@dataclass(frozen=True)
class ModelSpend:
    """What one model request, or one call beside it, spent, and who paid."""

    tokens: int
    cost_usd: Decimal
    paid_by: PaidBy


class MonthlyAllowanceSpent(UsageLimitExceeded):
    def __init__(self, resets_at: datetime) -> None:
        super().__init__(f"the monthly allowance is spent until {resets_at:%Y-%m-%d}")
        self.resets_at = resets_at


type AllowanceRead = Callable[[], Awaitable[datetime | None]]
type SpendCharge = Callable[[Sequence[ModelSpend]], Awaitable[bool]]


@dataclass
class SpendMeter:
    """The spend one caller metered, in the order it was recorded."""

    spent: list[ModelSpend] = field(default_factory=list)
    on_charge: SpendCharge | None = None
    allowance: AllowanceRead | None = None
    _charged: int = field(default=0, init=False, repr=False)
    _charging: asyncio.Lock = field(default_factory=asyncio.Lock, init=False)
    _writes: set[asyncio.Future[None]] = field(default_factory=set, init=False)

    def on(self, model_id: str) -> AbstractCapability[Any]:
        """The capability that meters each request of an agent on ``model_id``."""
        priced = get_model_entry(model_id) is not None
        return _MeteredRuns(
            payer=partial(turn_paid_by, model_id),
            record=self.record,
            allowance=self.allowance if priced else None,
        )

    async def record(self, spend: ModelSpend) -> None:
        self.spent.append(spend)
        await self.charge()

    def absorb(self, tokens: int, cost_usd: Decimal, paid_by: PaidBy) -> None:
        self.spent.append(ModelSpend(tokens=tokens, cost_usd=cost_usd, paid_by=paid_by))

    async def charge(self) -> None:
        write = asyncio.ensure_future(self._charge_unpaid())
        self._writes.add(write)
        write.add_done_callback(self._writes.discard)
        await asyncio.shield(write)

    async def _charge_unpaid(self) -> None:
        async with self._charging:
            charging = self.spent[self._charged :]
            if self.on_charge is None or not charging:
                return
            if await self.on_charge(charging):
                self._charged += len(charging)

    @property
    def tokens(self) -> int:
        return sum(spend.tokens for spend in self.spent)

    @property
    def cost_usd(self) -> Decimal:
        return sum((spend.cost_usd for spend in self.spent), Decimal(0))


def _spent(usage: RunUsage) -> bool:
    return usage.total_tokens > 0 or bool(usage.cost)


@dataclass
class _MeteredRuns(AbstractCapability[Any]):
    """Records the usage of every model request, a failed run's included, and
    refuses a request the deployment would pay for past a spent allowance."""

    payer: Callable[[], PaidBy]
    record: Callable[[ModelSpend], Awaitable[None]]
    allowance: AllowanceRead | None = None
    _seen: RunUsage = field(default_factory=RunUsage)

    async def _record_since(self, ctx: RunContext[Any]) -> None:
        usage = ctx.usage - self._seen
        if ctx.usage.cost is not None:
            usage.cost = ctx.usage.cost - (self._seen.cost or 0)
        self._seen = copy(ctx.usage)
        if not _spent(usage):
            return
        await self.record(
            ModelSpend(
                tokens=usage.total_tokens,
                cost_usd=RunPricing.of(ctx.model).cost(usage),
                paid_by=self.payer(),
            )
        )

    async def for_run(self, ctx: RunContext[Any]) -> AbstractCapability[Any]:
        return replace(self, _seen=copy(ctx.usage))

    async def before_model_request(
        self, ctx: RunContext[Any], request_context: ModelRequestContext
    ) -> ModelRequestContext:
        if self.allowance is None or self.payer() is not PaidBy.DEPLOYMENT:
            return request_context
        resets_at = await self.allowance()
        if resets_at is not None:
            raise MonthlyAllowanceSpent(resets_at)
        return request_context

    async def after_model_request(
        self,
        ctx: RunContext[Any],
        *,
        request_context: ModelRequestContext,
        response: ModelResponse,
    ) -> ModelResponse:
        await self._record_since(ctx)
        return response

    async def wrap_run(
        self,
        ctx: RunContext[Any],
        *,
        handler: WrapRunHandler,
    ) -> AgentRunResult[Any]:
        try:
            return await handler()
        finally:
            await self._record_since(ctx)


def _the_deployment() -> PaidBy:
    return PaidBy.DEPLOYMENT


async def _reported(spend: ModelSpend) -> None:
    report_spend(spend)


def deployment_runs_metered() -> AbstractCapability[Any]:
    return _MeteredRuns(payer=_the_deployment, record=_reported)


type SpendSink = Callable[[int, Decimal, PaidBy], None]

_scope: ContextVar[SpendSink | None] = ContextVar("spend_scope", default=None)


@contextmanager
def spend_to(sink: SpendSink) -> Iterator[None]:
    token = _scope.set(sink)
    try:
        yield
    finally:
        _scope.reset(token)


def report_spend(spend: ModelSpend) -> None:
    sink = _scope.get()
    if sink is None:
        logger.warning(
            "a paid call ran outside any spend scope",
            tokens=spend.tokens,
            cost_usd=str(spend.cost_usd),
            paid_by=spend.paid_by.value,
        )
        return
    sink(spend.tokens, spend.cost_usd, spend.paid_by)


@asynccontextmanager
async def spend_charged_on_exit(
    sink: SpendSink, charge: Callable[[], Awaitable[object]]
) -> AsyncIterator[None]:
    with spend_to(sink):
        try:
            yield
        finally:
            await charge()


@asynccontextmanager
async def spend_charged_to(
    session_factory: DBSessionFactory, *, user_id: UUID
) -> AsyncIterator[SpendMeter]:
    meter = SpendMeter()
    charge = partial(charge_spend, session_factory, user_id=user_id, spent=meter.spent)
    async with spend_charged_on_exit(meter.absorb, charge):
        yield meter


async def _allowance_resets(
    session_factory: DBSessionFactory, user_id: UUID
) -> datetime | None:
    async with session_factory() as session:
        budget = await spent_deployment_budget(session, user_id)
    return None if budget is None else budget.resets_at


def spent_allowance(
    session_factory: DBSessionFactory, *, user_id: UUID
) -> AllowanceRead:
    return partial(_allowance_resets, session_factory, user_id)


def _report_embedding(model: str, input_tokens: int) -> None:
    pricing = RunPricing(model, _EMBEDDING_PROVIDER, None)
    report_spend(
        ModelSpend(
            tokens=input_tokens,
            cost_usd=pricing.cost(RunUsage(input_tokens=input_tokens)),
            paid_by=PaidBy.DEPLOYMENT,
        )
    )


def install_spend_reporters() -> None:
    use_embedding_usage_reporter(
        lambda used: _report_embedding(used.model, used.input_tokens)
    )
    embeddings.use_embedding_usage_reporter(
        lambda used: _report_embedding(used.model, used.input_tokens)
    )


async def charge_spend(
    session_factory: DBSessionFactory,
    *,
    user_id: UUID,
    spent: Sequence[ModelSpend],
) -> bool:
    """Add each spend to the row of its payer, and say whether the rows hold it.

    A database refusal is logged.
    """
    if not spent:
        return True
    try:
        async with session_factory() as session:
            for spend in spent:
                await quota.accumulate(
                    session,
                    user_id=user_id,
                    tokens=spend.tokens,
                    cost_usd=spend.cost_usd,
                    paid_by=spend.paid_by,
                )
            await session.commit()
    except SQLAlchemyError:
        logger.warning("failed to charge a model run", runs=len(spent))
        return False
    return True
