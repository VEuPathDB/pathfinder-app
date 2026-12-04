from __future__ import annotations

import contextlib
from collections.abc import AsyncGenerator
from dataclasses import dataclass
from uuid import uuid4

import pytest
from assistant_core.persistence.models import Conversation
from assistant_core.platform.db import async_session_factory
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from veupathdb.auth_context import veupathdb_auth_token_ctx
from veupathdb.domain.parameters import MultiPickValue, StringValue
from veupathdb.domain.strategy import CombineOp, StrategyStepNode
from veupathdb.wdk import WDKStep, get_strategy_api

from strategist.domain.strategy.operations import UpdateStepParamsOp
from strategist.persistence.models import PersistedStrategyGraph, User
from strategist.platform.identity import STRATEGIST_ASSISTANT_ID
from strategist.services.strategies.commit import apply_and_commit
from strategist.services.strategies.context import StrategyMutationContext
from strategist.services.strategies.session_factory import build_strategy_session
from strategist.services.strategies.spec_build import build_strategy_from_spec

pytestmark = [pytest.mark.live_wdk, pytest.mark.asyncio]

_SITE = "microsporidiadb"
_ORGANISM = MultiPickValue(values=["Encephalitozoon intestinalis ATCC 50506"])
_PROFILE = "GenesByOrthologPattern"


@dataclass
class _Built:
    deps: StrategyMutationContext
    strategy_id: int


def _tree() -> StrategyStepNode:
    return StrategyStepNode(
        id="combined",
        search_name="__combine__",
        operator=CombineOp.INTERSECT,
        primary_input=StrategyStepNode(
            id="pattern",
            search_name=_PROFILE,
            parameters={
                "organism": _ORGANISM,
                "included_species": StringValue(value="eint"),
                "excluded_species": StringValue(value="ecun"),
            },
        ),
        secondary_input=StrategyStepNode(
            id="signal",
            search_name="GenesWithSignalPeptide",
            parameters={"organism": _ORGANISM},
        ),
    )


@pytest.fixture
async def built(
    require_wdk_creds: str,
    patch_app_db_engine: None,
    session_maker: async_sessionmaker[AsyncSession],
    db_cleaner: None,
) -> AsyncGenerator[_Built]:
    del patch_app_db_engine, db_cleaner
    reset = veupathdb_auth_token_ctx.set(require_wdk_creds)
    user_id, conv_id = uuid4(), uuid4()
    async with session_maker() as session:
        session.add(User(id=user_id))
        session.add(
            Conversation(
                assistant_id=STRATEGIST_ASSISTANT_ID,
                id=conv_id,
                user_id=user_id,
                site_id=_SITE,
                name="pattern",
            )
        )
        await session.commit()
    deps = StrategyMutationContext(
        site_id=_SITE,
        strategy_session=build_strategy_session(
            site_id=_SITE,
            strategy_graph=PersistedStrategyGraph(
                id=str(conv_id), name="pattern", strategy_ast=None, wdk_strategy_id=None
            ),
        ),
        conversation_id=conv_id,
        db_session_factory=async_session_factory,
    )
    outcome = await build_strategy_from_spec(deps=deps, root=_tree())
    assert outcome.failed_steps == [], outcome.failed_steps
    assert outcome.wdk_strategy_id is not None
    try:
        yield _Built(deps=deps, strategy_id=outcome.wdk_strategy_id)
    finally:
        with contextlib.suppress(Exception):
            await get_strategy_api(_SITE).delete_strategy(outcome.wdk_strategy_id)
        veupathdb_auth_token_ctx.reset(reset)


async def _held_pattern_step(built: _Built) -> WDKStep:
    held = await get_strategy_api(_SITE).get_strategy(built.strategy_id, fresh=True)
    (step,) = [s for s in held.steps.values() if s.search_name == _PROFILE]
    return step


async def test_the_built_pattern_step_holds_the_derived_pattern(built: _Built) -> None:
    step = await _held_pattern_step(built)

    assert step.search_config.parameters["profile_pattern"] == "%ecun:N%eint:Y%"
    assert (step.estimated_size or 0) > 0


async def test_an_edit_of_one_list_replaces_the_held_pattern(built: _Built) -> None:
    await apply_and_commit(
        deps=built.deps,
        op=UpdateStepParamsOp(
            step_id="pattern",
            parameters={"excluded_species": StringValue(value="ehel")},
        ),
    )

    step = await _held_pattern_step(built)
    assert step.search_config.parameters["profile_pattern"] == "%ehel:N%eint:Y%"
    assert step.search_config.parameters["excluded_species"] == "ehel"
