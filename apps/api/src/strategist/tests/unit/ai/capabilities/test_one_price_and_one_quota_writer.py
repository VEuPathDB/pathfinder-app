from __future__ import annotations

import ast
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import pytest
from assistant_core import quota
from assistant_core.platform.types import PaidBy
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncSession

from strategist.ai.capabilities.metering import ModelSpend, RunPricing, charge_spend
from strategist.tests._support.database import detached_session

_PACKAGE = Path(__file__).resolve().parents[4]
_METER = _PACKAGE / "ai" / "capabilities" / "metering.py"


def _prices_or_writes(tree: ast.AST) -> bool:
    for node in ast.walk(tree):
        match node:
            case ast.ImportFrom(module="assistant_core.cost"):
                return True
            case ast.ImportFrom(module="assistant_core.quota", names=names) if any(
                alias.name == "accumulate" for alias in names
            ):
                return True
            case ast.Attribute(value=ast.Name(id="quota"), attr="accumulate"):
                return True
            case _:
                continue
    return False


def test_only_the_meter_prices_a_run_and_writes_the_quota() -> None:
    sources = [
        path
        for path in _PACKAGE.rglob("*.py")
        if "tests" not in path.relative_to(_PACKAGE).parts
    ]

    found = [
        path.relative_to(_PACKAGE).as_posix()
        for path in sources
        if _prices_or_writes(ast.parse(path.read_text()))
    ]

    assert found == [_METER.relative_to(_PACKAGE).as_posix()]


@pytest.mark.parametrize(
    ("model_id", "pricing"),
    [
        ("openai:gpt-6-luna", RunPricing("gpt-6-luna", "openai", None)),
        ("gpt-6-luna", RunPricing("gpt-6-luna", None, None)),
        ("", RunPricing(None, None, None)),
    ],
)
def test_a_model_id_is_priced_as_its_provider_and_name(
    model_id: str, pricing: RunPricing
) -> None:
    assert RunPricing.of_id(model_id) == pricing


async def test_the_writer_says_the_rows_hold_the_spend(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rows: list[tuple[int, Decimal, PaidBy]] = []

    async def accumulate(
        session: AsyncSession,
        *,
        tokens: int,
        cost_usd: Decimal,
        paid_by: PaidBy,
        **_: object,
    ) -> None:
        del session
        rows.append((tokens, cost_usd, paid_by))

    monkeypatch.setattr(quota, "accumulate", accumulate)
    spent = [
        ModelSpend(tokens=10, cost_usd=Decimal("0.01"), paid_by=PaidBy.DEPLOYMENT),
        ModelSpend(tokens=4, cost_usd=Decimal("0.02"), paid_by=PaidBy.USER),
    ]

    held = await charge_spend(detached_session, user_id=uuid4(), spent=spent)

    assert held is True
    assert rows == [
        (10, Decimal("0.01"), PaidBy.DEPLOYMENT),
        (4, Decimal("0.02"), PaidBy.USER),
    ]


async def test_a_refused_write_says_the_rows_do_not_hold_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def refuse(session: AsyncSession, **_: object) -> None:
        del session
        statement = "insert"
        raise OperationalError(statement, {}, ConnectionError(statement))

    monkeypatch.setattr(quota, "accumulate", refuse)
    spent = [ModelSpend(tokens=10, cost_usd=Decimal(1), paid_by=PaidBy.DEPLOYMENT)]

    held = await charge_spend(detached_session, user_id=uuid4(), spent=spent)

    assert held is False
