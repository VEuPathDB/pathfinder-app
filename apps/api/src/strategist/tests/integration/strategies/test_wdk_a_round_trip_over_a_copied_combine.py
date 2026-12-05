from __future__ import annotations

import contextlib
from collections.abc import AsyncGenerator
from uuid import uuid4

import pytest
from assistant_core.persistence.models import Conversation
from assistant_core.platform.db import async_session_factory
from veupathdb.auth_context import veupathdb_auth_token_ctx
from veupathdb.domain.parameters import MultiPickValue, SinglePickValue, StringValue
from veupathdb.domain.strategy import (
    COMBINE_SEARCH_NAME,
    CombineOp,
    StrategyStepNode,
)
from veupathdb.wdk import WDKStepTree, get_strategy_api

from strategist.domain.root_genes import STEP_IDS_CAP
from strategist.domain.strategy.operations import AddTransformOp, DuplicateStepOp
from strategist.persistence.models import PersistedStrategyGraph, User
from strategist.platform.identity import STRATEGIST_ASSISTANT_ID
from strategist.services.gene_sets.step_genes import first_step_gene_ids
from strategist.services.strategies.commit import apply_operations_and_commit
from strategist.services.strategies.context import StrategyMutationContext
from strategist.services.strategies.session_factory import build_strategy_session
from strategist.services.strategies.sync_state import ensure_sync_state
from strategist.services.strategies.tree_build import build_the_tree

pytestmark = [pytest.mark.live_wdk, pytest.mark.asyncio]

_SITE = "plasmodb"
_SOURCE = "Plasmodium falciparum 3D7"
_TARGET = "Plasmodium vivax P01"


def _seed() -> StrategyStepNode:
    organism = MultiPickValue(values=[_SOURCE])
    return StrategyStepNode(
        id="step_seed",
        search_name=COMBINE_SEARCH_NAME,
        operator=CombineOp.INTERSECT,
        primary_input=StrategyStepNode(
            id="step_signalp",
            search_name="GenesWithSignalPeptide",
            parameters={
                "organism": organism,
                "signalp_version": SinglePickValue(value="SignalP-6.0"),
            },
        ),
        secondary_input=StrategyStepNode(
            id="step_tm",
            search_name="GenesByTransmembraneDomains",
            parameters={
                "organism": organism,
                "min_tm": StringValue(value="2"),
                "max_tm": StringValue(value="99"),
            },
        ),
    )


def _orthologs(step_id: str, organism: str) -> StrategyStepNode:
    return StrategyStepNode(
        id=step_id,
        search_name="GenesByOrthologs",
        parameters={
            "organism": MultiPickValue(values=[organism]),
            "isSyntenic": SinglePickValue(value="yes"),
        },
    )


def _size(tree: WDKStepTree) -> int:
    inputs = [
        each for each in (tree.primary_input, tree.secondary_input) if each is not None
    ]
    return 1 + sum(_size(each) for each in inputs)


@pytest.fixture
async def deps(
    require_wdk_creds: str, patch_app_db_engine: None, db_cleaner: None
) -> AsyncGenerator[StrategyMutationContext]:
    del patch_app_db_engine, db_cleaner
    reset = veupathdb_auth_token_ctx.set(require_wdk_creds)
    user_id, conversation_id = uuid4(), uuid4()
    async with async_session_factory() as session:
        session.add(User(id=user_id))
        await session.flush()
        session.add(
            Conversation(
                assistant_id=STRATEGIST_ASSISTANT_ID,
                id=conversation_id,
                user_id=user_id,
                site_id=_SITE,
                name="round trip",
            )
        )
        await session.commit()
    made = StrategyMutationContext(
        site_id=_SITE,
        strategy_session=build_strategy_session(
            site_id=_SITE,
            strategy_graph=PersistedStrategyGraph(
                id=str(conversation_id),
                name="round trip",
                strategy_ast=None,
                wdk_strategy_id=None,
            ),
        ),
        conversation_id=conversation_id,
        db_session_factory=async_session_factory,
    )
    try:
        yield made
    finally:
        strategy_id = ensure_sync_state(made.strategy_session).wdk_strategy_id
        if strategy_id is not None:
            with contextlib.suppress(Exception):
                await get_strategy_api(_SITE).delete_strategy(strategy_id)
        veupathdb_auth_token_ctx.reset(reset)


async def _root_genes(deps: StrategyMutationContext) -> set[str]:
    root = ensure_sync_state(deps.strategy_session).wdk_root_step_id
    assert root is not None
    listed = await first_step_gene_ids(_SITE, root, limit=STEP_IDS_CAP)
    assert len(listed.gene_ids) == listed.total
    return set(listed.gene_ids)


async def test_a_round_trip_over_a_copied_combine_keeps_seed_genes(
    deps: StrategyMutationContext,
) -> None:
    built = await build_the_tree(deps=deps, root=_seed())
    assert built.failed_steps == []
    seed = await _root_genes(deps)

    committed = await apply_operations_and_commit(
        deps=deps,
        ops=[
            DuplicateStepOp(
                source_step_id="step_seed",
                duplicate_step_id="step_seed_copy",
                combine_step_id="step_kept",
            ),
            AddTransformOp(
                step=_orthologs("step_to_vivax", _TARGET),
                input_id="step_seed_copy",
                mode="before-consumer",
            ),
            AddTransformOp(
                step=_orthologs("step_back", _SOURCE),
                input_id="step_to_vivax",
                mode="before-consumer",
            ),
        ],
    )

    assert committed.failed_step_ids == []
    kept = await _root_genes(deps)
    assert 0 < len(kept) < len(seed), (len(seed), len(kept))
    assert kept <= seed, sorted(kept - seed)
    sync_state = ensure_sync_state(deps.strategy_session)
    assert sync_state.wdk_strategy_id is not None
    held = await get_strategy_api(_SITE).get_strategy(sync_state.wdk_strategy_id)
    assert _size(held.step_tree) == 9
