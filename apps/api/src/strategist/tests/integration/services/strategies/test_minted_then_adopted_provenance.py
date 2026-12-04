"""A caller that mints a strategy and then adopts it states the claim.

The gold-strategy builder creates the VEuPathDB strategy before the thread
exists, so the adoption cannot read the claim off the site.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator
from unittest.mock import AsyncMock, Mock
from uuid import UUID, uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from veupathdb.wdk import (
    StrategyAPI,
    WDKAnswer,
    WDKIdentifier,
    WDKSearchConfig,
    WDKStep,
    WDKStrategyDetails,
)

from strategist.persistence.models import User
from strategist.persistence.repositories.conversation import ConversationRepository
from strategist.services.eval import build_gold_strategy
from strategist.services.strategies import _tree_write, commit_tree, organism_params
from strategist.tests._support.wdk_write_stubs import keeps_every_value

_SITE = "plasmodb"
_GOLD_STRATEGY = 9001
_STEP = 5001


@pytest.fixture
async def db_session(
    session_maker: async_sessionmaker[AsyncSession],
    db_cleaner: None,
) -> AsyncGenerator[AsyncSession]:
    del db_cleaner
    async with session_maker() as session:
        yield session


@pytest.fixture
async def seed_user(db_session: AsyncSession) -> User:
    user = User(id=uuid4())
    db_session.add(user)
    await db_session.flush()
    await db_session.commit()
    return user


def _minting_api(strategy_id: int) -> StrategyAPI:
    """A site that accepts one step, one strategy, and reads it back."""
    api = Mock(spec=StrategyAPI)
    api.create_step = AsyncMock(return_value=WDKIdentifier(id=_STEP))
    api.create_strategy = AsyncMock(return_value=WDKIdentifier(id=strategy_id))
    api.find_step = AsyncMock(
        return_value=WDKStep(
            id=_STEP, search_name="GenesByTaxon", search_config=WDKSearchConfig()
        )
    )
    api.get_step_answer = AsyncMock(
        return_value=WDKAnswer.model_validate(
            {"meta": {"totalCount": 0}, "records": []}
        )
    )
    api.get_strategy = AsyncMock(
        return_value=WDKStrategyDetails.model_validate(
            {
                "strategyId": strategy_id,
                "rootStepId": _STEP,
                "name": "minted here",
                "stepTree": {"stepId": _STEP},
                "steps": {
                    str(_STEP): {
                        "id": _STEP,
                        "searchName": "GenesByTaxon",
                        "searchConfig": {"parameters": {}},
                        "estimatedSize": 3,
                    }
                },
                "recordClassName": "transcript",
            }
        )
    )
    return api


def _step_tree() -> dict[str, object]:
    return {
        "id": "step_a",
        "searchName": "GenesByTaxon",
        "recordType": "transcript",
        "parameters": {},
    }


async def _provenance(
    session_maker: async_sessionmaker[AsyncSession], conv_id: UUID
) -> bool:
    async with session_maker() as verify:
        row = await ConversationRepository(verify).get_strategy(conv_id)
    return row.wdk_strategy_created_here


async def test_a_gold_strategy_thread_claims_the_strategy_it_minted(
    seed_user: User,
    session_maker: async_sessionmaker[AsyncSession],
    patch_app_db_engine: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    del patch_app_db_engine
    api = _minting_api(_GOLD_STRATEGY)
    monkeypatch.setattr("strategist.services.eval.get_strategy_api", lambda _site: api)
    monkeypatch.setattr(commit_tree, "get_strategy_api", lambda _site: api)
    monkeypatch.setattr(commit_tree, "validate_parameters", keeps_every_value)

    async def _no_marks(*_args: object) -> dict[str, str]:
        return {}

    async def _no_organisms(*_args: object) -> dict[str, frozenset[str]]:
        return {}

    monkeypatch.setattr(_tree_write, "tree_organism_parameters", _no_marks)
    monkeypatch.setattr(organism_params, "tree_dataset_organisms", _no_organisms)

    result = await build_gold_strategy(
        gold_id="gold-1",
        site_id=_SITE,
        step_tree=_step_tree(),
        user_id=seed_user.id,
    )

    assert result.wdk_strategy_id == _GOLD_STRATEGY
    assert result.conversation_id is not None
    assert await _provenance(session_maker, result.conversation_id) is True
