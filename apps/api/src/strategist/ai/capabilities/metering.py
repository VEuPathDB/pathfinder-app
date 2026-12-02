"""The price of a model run, the scope that collects what a turn spends, and the
one writer of the usage rows.

Each run is charged on the row of the key that paid for it.
"""

from __future__ import annotations

from collections.abc import (
    AsyncIterator,
    Awaitable,
    Callable,
    Iterator,
    Sequence,
)
from contextlib import asynccontextmanager, contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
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
from pydantic_ai.models import AbstractModel
from pydantic_ai.run import AgentRunResult
from pydantic_ai.usage import RunUsage
from sqlalchemy.exc import SQLAlchemyError
from veupathdb_mcp import embeddings

from strategist.platform.model_keys import turn_paid_by

logger = get_logger(__name__)

__all__ = [
    "ModelSpend",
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
    """What one run spent, and who paid for it."""

    tokens: int
    cost_usd: Decimal
    paid_by: PaidBy


@dataclass
class SpendMeter:
    """The runs one caller metered, in the order they ended."""

    spent: list[ModelSpend] = field(default_factory=list)

    def on(self, model_id: str) -> AbstractCapability[Any]:
        """The capability that meters each run of an agent on ``model_id``."""
        return _MeteredRuns(payer=partial(turn_paid_by, model_id), record=self.record)

    def record(self, spend: ModelSpend) -> None:
        self.spent.append(spend)

    def absorb(self, tokens: int, cost_usd: Decimal, paid_by: PaidBy) -> None:
        self.spent.append(ModelSpend(tokens=tokens, cost_usd=cost_usd, paid_by=paid_by))

    @property
    def tokens(self) -> int:
        return sum(spend.tokens for spend in self.spent)

    @property
    def cost_usd(self) -> Decimal:
        return sum((spend.cost_usd for spend in self.spent), Decimal(0))


@dataclass
class _MeteredRuns(AbstractCapability[Any]):
    """Records the usage of every run, a run that fails included."""

    payer: Callable[[], PaidBy]
    record: Callable[[ModelSpend], None]

    async def wrap_run(
        self,
        ctx: RunContext[Any],
        *,
        handler: WrapRunHandler,
    ) -> AgentRunResult[Any]:
        try:
            return await handler()
        finally:
            self.record(
                ModelSpend(
                    tokens=ctx.usage.total_tokens,
                    cost_usd=RunPricing.of(ctx.model).cost(ctx.usage),
                    paid_by=self.payer(),
                )
            )


def _the_deployment() -> PaidBy:
    return PaidBy.DEPLOYMENT


def deployment_runs_metered() -> AbstractCapability[Any]:
    return _MeteredRuns(payer=_the_deployment, record=report_spend)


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
    """Add each run to the row of its payer, and say whether the rows hold it.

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
