from __future__ import annotations

import contextlib
from collections.abc import AsyncGenerator
from uuid import uuid4

import pytest
from assistant_core.persistence.models import Conversation
from assistant_core.platform.db import async_session_factory
from veupathdb.auth_context import veupathdb_auth_token_ctx
from veupathdb.domain.parameters import MultiPickValue, StringValue
from veupathdb.domain.strategy import StrategyStepNode
from veupathdb.wdk import get_strategy_api

from strategist.assistants.strategist_spec import strategy_change_chunks
from strategist.domain.root_genes import STEP_IDS_CAP
from strategist.domain.strategy.operations import UpdateStepParamsOp
from strategist.persistence.models import PersistedStrategyGraph, User
from strategist.persistence.repositories.strategy_revision import (
    StrategyRevisionRepository,
)
from strategist.platform.identity import STRATEGIST_ASSISTANT_ID
from strategist.services.conversations.turns import writes_named_by
from strategist.services.gene_sets.step_genes import first_step_gene_ids
from strategist.services.strategies.commit import apply_and_commit
from strategist.services.strategies.context import StrategyMutationContext
from strategist.services.strategies.session_factory import build_strategy_session
from strategist.services.strategies.sync_state import ensure_sync_state
from strategist.services.strategies.tree_build import build_the_tree

pytestmark = [pytest.mark.live_wdk, pytest.mark.asyncio]

_SITE = "plasmodb"
_ORGANISM = "Plasmodium falciparum 3D7"


def _text_leaf(expression: str) -> StrategyStepNode:
    return StrategyStepNode(
        id="text",
        search_name="GenesByText",
        parameters={
            "text_expression": StringValue(value=expression),
            "text_fields": MultiPickValue(values=["product"]),
            "document_type": StringValue(value="gene"),
            "text_search_organism": MultiPickValue(values=[_ORGANISM]),
        },
    )


@pytest.fixture
async def thread(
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
                name="gene diff",
            )
        )
        await session.commit()
    deps = StrategyMutationContext(
        site_id=_SITE,
        strategy_session=build_strategy_session(
            site_id=_SITE,
            strategy_graph=PersistedStrategyGraph(
                id=str(conversation_id),
                name="gene diff",
                strategy_ast=None,
                wdk_strategy_id=None,
            ),
        ),
        conversation_id=conversation_id,
        db_session_factory=async_session_factory,
    )
    try:
        yield deps
    finally:
        wdk_strategy = ensure_sync_state(deps.strategy_session).wdk_strategy_id
        if wdk_strategy is not None:
            with contextlib.suppress(Exception):
                await get_strategy_api(_SITE).delete_strategy(wdk_strategy)
        veupathdb_auth_token_ctx.reset(reset)


async def _root_ids(deps: StrategyMutationContext) -> set[str]:
    root = ensure_sync_state(deps.strategy_session).wdk_root_step_id
    assert root is not None
    listed = await first_step_gene_ids(_SITE, root, limit=STEP_IDS_CAP)
    assert len(listed.gene_ids) == listed.total
    return set(listed.gene_ids)


async def test_a_narrowing_turn_stores_the_ids_it_dropped(
    thread: StrategyMutationContext,
) -> None:
    conversation_id = thread.conversation_id
    assert conversation_id is not None
    first, second = uuid4(), uuid4()
    with writes_named_by(first):
        built = await build_the_tree(deps=thread, root=_text_leaf("kinase transporter"))
    assert built.failed_steps == []
    broad = await _root_ids(thread)

    with writes_named_by(second):
        await apply_and_commit(
            deps=thread,
            op=UpdateStepParamsOp(
                step_id="text",
                parameters={"text_expression": StringValue(value="kinase")},
            ),
        )
    narrow = await _root_ids(thread)
    chunks = await strategy_change_chunks(conversation_id, message_id=second)

    async with async_session_factory() as session:
        revisions = StrategyRevisionRepository(session)
        before = await revisions.before_the_turn(conversation_id, message_id=second)
        last = await revisions.named_by(conversation_id, message_id=second)
    assert before is not None
    assert before.root_genes is not None
    assert last is not None
    assert last.root_genes is not None
    assert set(before.root_genes.ids or ()) == broad
    assert set(last.root_genes.ids or ()) == narrow
    data = chunks[0]["data"]
    assert data["countBefore"] > data["countAfter"]
    assert set(data["dropped"]["ids"]) == broad - narrow
    assert set(data["added"]["ids"]) == narrow - broad
    assert data["dropped"]["count"] == len(broad - narrow) > 0
    assert data["dropped"]["tooLarge"] is False
