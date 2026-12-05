from __future__ import annotations

import contextlib
from collections.abc import AsyncGenerator
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID, uuid4

import pytest
from assistant_core.persistence.models import Conversation
from assistant_core.platform.db import async_session_factory
from veupathdb.auth_context import veupathdb_auth_token_ctx
from veupathdb.domain.parameters import MultiPickValue, StringValue
from veupathdb.domain.strategy import StrategyStepNode
from veupathdb.wdk import get_strategy_api

from strategist.ai.lead.lead_tools import clear_the_strategy
from strategist.ai.single.restores import undo_last_change
from strategist.assistants.strategist_spec import strategy_change_chunks
from strategist.domain.root_genes import STEP_IDS_CAP
from strategist.domain.strategy.operations import UpdateStepParamsOp
from strategist.domain.turn_writes import TurnWrites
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
from strategist.tests._support.run_context import lead_run_context

pytestmark = [pytest.mark.live_wdk, pytest.mark.asyncio]

_SITE = "plasmodb"
_ORGANISM = "Plasmodium falciparum 3D7"
_BROAD = "kinase transporter"
_NARROW = "kinase"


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


@dataclass
class _Thread:
    conversation_id: UUID
    deps: StrategyMutationContext
    made: set[int] = field(default_factory=set)

    def turn(self) -> TurnWrites:
        return TurnWrites(conversation_id=self.conversation_id, message_id=uuid4())

    async def root_ids(self) -> set[str]:
        sync_state = ensure_sync_state(self.deps.strategy_session)
        root = sync_state.wdk_root_step_id
        assert root is not None
        if sync_state.wdk_strategy_id is not None:
            self.made.add(sync_state.wdk_strategy_id)
        listed = await first_step_gene_ids(_SITE, root, limit=STEP_IDS_CAP)
        assert len(listed.gene_ids) == listed.total
        return set(listed.gene_ids)

    async def build(self, expression: str) -> set[str]:
        with writes_named_by(self.turn()):
            built = await build_the_tree(deps=self.deps, root=_text_leaf(expression))
        assert built.failed_steps == []
        return await self.root_ids()

    async def narrow(self, turn: TurnWrites) -> None:
        with writes_named_by(turn):
            await apply_and_commit(
                deps=self.deps,
                op=UpdateStepParamsOp(
                    step_id="text",
                    parameters={"text_expression": StringValue(value=_NARROW)},
                ),
            )

    def tool_context(self) -> Any:
        return lead_run_context(
            conversation_id=self.conversation_id,
            strategy_session=self.deps.strategy_session,
            db_session_factory=async_session_factory,
            tool_call_id="call_1",
        )


async def _change(turn: TurnWrites) -> dict[str, Any]:
    with writes_named_by(turn):
        chunks = await strategy_change_chunks(
            turn.conversation_id, message_id=turn.message_id
        )
    data: dict[str, Any] = chunks[0]["data"]
    return data


@pytest.fixture
async def thread(
    require_wdk_creds: str, patch_app_db_engine: None, db_cleaner: None
) -> AsyncGenerator[_Thread]:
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
    made = _Thread(
        conversation_id=conversation_id,
        deps=StrategyMutationContext(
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
        ),
    )
    try:
        yield made
    finally:
        latest = ensure_sync_state(made.deps.strategy_session).wdk_strategy_id
        for wdk_strategy in {*made.made, *([] if latest is None else [latest])}:
            with contextlib.suppress(Exception):
                await get_strategy_api(_SITE).delete_strategy(wdk_strategy)
        veupathdb_auth_token_ctx.reset(reset)


async def test_a_narrowing_turn_stores_the_ids_it_dropped(thread: _Thread) -> None:
    broad = await thread.build(_BROAD)
    second = thread.turn()
    await thread.narrow(second)
    narrow = await thread.root_ids()
    data = await _change(second)

    async with async_session_factory() as session:
        revisions = StrategyRevisionRepository(session)
        before = await revisions.before_the_turn(
            thread.conversation_id, message_id=second.message_id
        )
        last = await revisions.named_by(
            thread.conversation_id, message_id=second.message_id
        )
    assert before is not None
    assert before.root_genes is not None
    assert last is not None
    assert last.root_genes is not None
    assert set(before.root_genes.ids or ()) == broad
    assert set(last.root_genes.ids or ()) == narrow
    assert data["countBefore"] > data["countAfter"]
    assert set(data["dropped"]["ids"]) == broad - narrow
    assert set(data["added"]["ids"]) == narrow - broad
    assert data["dropped"]["count"] == len(broad - narrow) > 0
    assert data["dropped"]["tooLarge"] is False


async def test_an_undo_turn_adds_back_the_genes_the_change_dropped(
    thread: _Thread,
) -> None:
    broad = await thread.build(_BROAD)
    await thread.narrow(thread.turn())
    narrow = await thread.root_ids()
    undo = thread.turn()

    with writes_named_by(undo):
        await undo_last_change(thread.tool_context())
    data = await _change(undo)

    assert await thread.root_ids() == broad
    assert set(data["added"]["ids"]) == broad - narrow
    assert data["added"]["count"] == len(broad - narrow) > 0
    assert data["dropped"] == {"count": 0, "ids": [], "tooLarge": False}


async def test_a_clear_turn_drops_every_gene_the_strategy_held(
    thread: _Thread,
) -> None:
    broad = await thread.build(_BROAD)
    clear = thread.turn()

    with writes_named_by(clear):
        await clear_the_strategy(thread.tool_context())
    data = await _change(clear)

    assert set(data["dropped"]["ids"]) == broad
    assert data["dropped"]["count"] == len(broad)
    assert data["added"] == {"count": 0, "ids": [], "tooLarge": False}
