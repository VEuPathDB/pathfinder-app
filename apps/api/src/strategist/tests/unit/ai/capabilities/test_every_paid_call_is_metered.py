from __future__ import annotations

from collections.abc import Iterator
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
import veupathdb_mcp.embeddings.usage
from assistant_core import quota
from assistant_core.embeddings.usage import (
    EmbeddingUsage,
    report_embedding_usage,
    use_embedding_usage_reporter,
)
from assistant_core.platform.types import PaidBy
from sqlalchemy.ext.asyncio import AsyncSession

from strategist.ai.capabilities import security
from strategist.ai.capabilities.metering import (
    ModelSpend,
    install_spend_reporters,
    report_spend,
    spend_charged_to,
    spend_to,
)
from strategist.tests._support.database import detached_session

type Spent = list[tuple[int, Decimal, PaidBy]]

_MILLION = 1_000_000


@pytest.fixture
def reporters() -> Iterator[None]:
    install_spend_reporters()
    yield
    veupathdb_mcp.embeddings.usage.use_embedding_usage_reporter(None)
    use_embedding_usage_reporter(None)


async def test_a_judgement_is_spent_by_the_deployment() -> None:
    spent: Spent = []
    security._judge_on.cache_clear()

    with spend_to(lambda t, c, p: spent.append((t, c, p))):
        await security._judge().judge("Which kinases are essential?")

    [(tokens, _, paid_by)] = spent
    assert tokens > 0
    assert paid_by is PaidBy.DEPLOYMENT


@pytest.mark.usefixtures("reporters")
def test_a_runtime_embedding_is_spent_by_the_deployment_at_the_snapshot_price() -> None:
    spent: Spent = []

    with spend_to(lambda t, c, p: spent.append((t, c, p))):
        report_embedding_usage(EmbeddingUsage("text-embedding-3-large", _MILLION))

    assert spent == [(_MILLION, Decimal("0.13"), PaidBy.DEPLOYMENT)]


@pytest.mark.usefixtures("reporters")
def test_a_catalog_embedding_is_spent_by_the_deployment_at_the_snapshot_price() -> None:
    spent: Spent = []

    with spend_to(lambda t, c, p: spent.append((t, c, p))):
        veupathdb_mcp.embeddings.usage.report_embedding_usage(
            veupathdb_mcp.embeddings.usage.EmbeddingUsage(
                "text-embedding-3-large", _MILLION
            )
        )

    assert spent == [(_MILLION, Decimal("0.13"), PaidBy.DEPLOYMENT)]


async def test_a_scope_charges_its_spend_to_the_researcher_on_exit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rows: list[tuple[UUID, int, PaidBy]] = []

    async def accumulate(
        session: AsyncSession,
        *,
        user_id: UUID,
        tokens: int,
        paid_by: PaidBy,
        **_: object,
    ) -> None:
        del session
        rows.append((user_id, tokens, paid_by))

    monkeypatch.setattr(quota, "accumulate", accumulate)
    researcher = uuid4()

    async with spend_charged_to(detached_session, user_id=researcher):
        report_spend(ModelSpend(30, Decimal("0.01"), PaidBy.DEPLOYMENT))
        assert rows == []

    assert rows == [(researcher, 30, PaidBy.DEPLOYMENT)]


def test_an_inner_scope_takes_the_spend_from_the_outer_one() -> None:
    outer: Spent = []
    inner: Spent = []

    with spend_to(lambda t, c, p: outer.append((t, c, p))):
        with spend_to(lambda t, c, p: inner.append((t, c, p))):
            report_spend(ModelSpend(5, Decimal(1), PaidBy.USER))
        report_spend(ModelSpend(7, Decimal(2), PaidBy.DEPLOYMENT))

    assert (outer, inner) == (
        [(7, Decimal(2), PaidBy.DEPLOYMENT)],
        [(5, Decimal(1), PaidBy.USER)],
    )
