"""Every token lands in the monthly ledger, on the row of whoever paid for it."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from decimal import Decimal

import pytest
from assistant_core.persistence.models import MonthlyUsage
from assistant_core.platform.db import async_session_factory
from assistant_core.platform.types import PaidBy
from sqlalchemy import select
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from strategist.ai.capabilities.metering import ModelSpend, charge_spend
from strategist.persistence.models import User
from strategist.tests.integration.http.conftest import make_user


@pytest.fixture
async def user(
    session_maker: async_sessionmaker[AsyncSession],
    db_cleaner: None,
    patch_app_db_engine: None,
) -> AsyncGenerator[User]:
    del db_cleaner, patch_app_db_engine
    async with session_maker() as session:
        yield await make_user(session)


async def _rows(user: User) -> dict[PaidBy, tuple[int, Decimal]]:
    async with async_session_factory() as session:
        result = await session.execute(
            select(MonthlyUsage).where(MonthlyUsage.user_id == user.id)
        )
        return {
            row.paid_by: (row.total_tokens, row.total_cost_usd)
            for row in result.scalars()
        }


async def test_a_run_beside_the_lead_lands_on_the_row_of_its_payer(user: User) -> None:
    await charge_spend(
        async_session_factory,
        user_id=user.id,
        spent=[
            ModelSpend(tokens=40, cost_usd=Decimal("0.0004"), paid_by=PaidBy.USER),
            ModelSpend(
                tokens=25, cost_usd=Decimal("0.0002"), paid_by=PaidBy.DEPLOYMENT
            ),
            ModelSpend(tokens=10, cost_usd=Decimal("0.0001"), paid_by=PaidBy.USER),
        ],
    )

    assert await _rows(user) == {
        PaidBy.USER: (50, Decimal("0.0005")),
        PaidBy.DEPLOYMENT: (25, Decimal("0.0002")),
    }


async def test_a_database_that_refuses_the_charge_leaves_the_turn_standing(
    user: User,
) -> None:
    def _refusing() -> AsyncSession:
        msg = "the database refused the connection"
        raise OperationalError(msg, None, ConnectionRefusedError())

    await charge_spend(
        _refusing,
        user_id=user.id,
        spent=[ModelSpend(tokens=40, cost_usd=Decimal("0.0004"), paid_by=PaidBy.USER)],
    )

    assert await _rows(user) == {}
