from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator
from decimal import Decimal

import pytest
from assistant_core.graph.thread_history import thread_history
from assistant_core.persistence.models import MonthlyUsage
from assistant_core.platform.types import PaidBy
from langgraph.runtime import Runtime
from pydantic import SecretStr
from pydantic_ai.messages import ModelRequest, ModelResponse, TextPart, UserPromptPart
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from strategist.ai.capabilities.metering import charge_spend
from strategist.ai.graph import _explore_run, explore_node
from strategist.ai.graph.explore_node import make_explore_node
from strategist.persistence.models import User
from strategist.services.provider_keys import store_key
from strategist.services.turn_payment import turn_payment
from strategist.tests._support.explore_turns import (
    ExploreDoubles,
    explore_state,
    install_explore_doubles,
    update_of,
)
from strategist.tests._support.models import DEFAULT_MODEL
from strategist.tests._support.priced_turns import (
    ASKED,
    REQUEST_COST,
    PricedPlay,
    read_call,
)
from strategist.tests._support.provider_keys import sealed_provider_keys
from strategist.tests._support.run_context import turn_runtime
from strategist.tests.integration.http.conftest import make_user

_PROMPT = "Rank the vaccine candidates"


@pytest.fixture
async def user(
    session_maker: async_sessionmaker[AsyncSession],
    db_cleaner: None,
    patch_app_db_engine: None,
) -> AsyncGenerator[User]:
    del db_cleaner, patch_app_db_engine
    async with session_maker() as session:
        yield await make_user(session)


@pytest.fixture
def doubles(monkeypatch: pytest.MonkeyPatch) -> ExploreDoubles:
    doubles = install_explore_doubles(monkeypatch)
    monkeypatch.setattr(_explore_run, "charge_spend", charge_spend)
    return doubles


@pytest.fixture
def played(monkeypatch: pytest.MonkeyPatch, doubles: ExploreDoubles) -> PricedPlay:
    del doubles
    play = PricedPlay()
    monkeypatch.setattr(
        explore_node, "resolve_explore_model_context", play.seat(DEFAULT_MODEL)
    )
    return play


async def _run(
    user: User, session_maker: async_sessionmaker[AsyncSession]
) -> dict[str, object]:
    state = explore_state(_PROMPT).model_copy(update={"user_id": user.id})
    runtime = Runtime(
        context=turn_runtime(user_id=user.id, db_session_factory=session_maker)
    )
    return update_of(await make_explore_node()(state, runtime=runtime))


async def _deployment_cost(
    user: User, session_maker: async_sessionmaker[AsyncSession]
) -> Decimal:
    async with session_maker() as session:
        row = await session.scalar(
            select(MonthlyUsage).where(
                MonthlyUsage.user_id == user.id,
                MonthlyUsage.paid_by == PaidBy.DEPLOYMENT,
            )
        )
    return Decimal(0) if row is None else row.total_cost_usd


async def _limit_to_one_request(
    user: User, session_maker: async_sessionmaker[AsyncSession]
) -> None:
    async with session_maker() as session:
        held = await session.get_one(User, user.id)
        held.monthly_cost_limit_usd = float(REQUEST_COST)
        await session.commit()


@pytest.mark.foreign_tool_names("the turn runs on a toolset of test reads")
async def test_a_cancelled_run_is_charged_for_its_requests(
    user: User,
    session_maker: async_sessionmaker[AsyncSession],
    played: PricedPlay,
) -> None:
    played.steps = [read_call("read-1"), read_call("read-2"), ASKED]
    played.hold_at = 2
    turn = asyncio.create_task(_run(user, session_maker))
    await played.held.wait()
    charged_before_the_cancel = await _deployment_cost(user, session_maker)

    turn.cancel()
    await turn

    assert charged_before_the_cancel == 2 * REQUEST_COST
    assert played.requests == 2
    assert await _deployment_cost(user, session_maker) == 2 * REQUEST_COST


@pytest.mark.foreign_tool_names("the turn runs on a toolset of test reads")
async def test_a_spent_allowance_stops_the_next_request(
    user: User,
    session_maker: async_sessionmaker[AsyncSession],
    played: PricedPlay,
    doubles: ExploreDoubles,
) -> None:
    await _limit_to_one_request(user, session_maker)
    played.steps = [read_call("read-1"), ASKED]

    update = await _run(user, session_maker)

    async with session_maker() as session:
        spent = (await turn_payment(session, user.id, [DEFAULT_MODEL])).budget
    assert spent is not None
    resets = f"{spent.resets_at:%B} {spent.resets_at.day}, {spent.resets_at.year}"
    [reply] = doubles.replies()
    assert played.requests == 1
    assert reply == (
        "I stopped this turn because your monthly allowance is spent. Say "
        f"continue after it resets on {resets} and I will go on from where I "
        "stopped."
    )
    assert await _deployment_cost(user, session_maker) == REQUEST_COST
    kept = thread_history(str(update["thread_messages_json"])) or []
    asked, stopped = kept[0], kept[-1]
    assert isinstance(asked, ModelRequest)
    assert [p.content for p in asked.parts if isinstance(p, UserPromptPart)] == [
        _PROMPT
    ]
    assert isinstance(stopped, ModelResponse)
    assert stopped.parts == [TextPart(content=reply)]


@pytest.mark.foreign_tool_names("the turn runs on a toolset of test reads")
async def test_a_turn_the_deployment_pays_for_is_checked_whatever_keys_are_stored(
    user: User,
    session_maker: async_sessionmaker[AsyncSession],
    played: PricedPlay,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await _limit_to_one_request(user, session_maker)
    with sealed_provider_keys(monkeypatch):
        async with session_maker() as session:
            await store_key(session, user.id, "openai", SecretStr("sk-stored"))
            await session.commit()
        played.steps = [read_call("read-1"), ASKED]

        await _run(user, session_maker)

    assert played.requests == 1
    assert await _deployment_cost(user, session_maker) == REQUEST_COST
