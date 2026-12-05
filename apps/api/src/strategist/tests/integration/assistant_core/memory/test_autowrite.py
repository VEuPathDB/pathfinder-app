from __future__ import annotations

import os
from uuid import uuid4

import pytest
from assistant_core.memory.autowrite import auto_write_memories
from assistant_core.memory.lifespan import lifespan_memory_store
from assistant_core.memory.store import MemoryStore
from assistant_core.memory.tombstones import TombstoneRepository
from assistant_core.platform.db import async_session_factory

from strategist.ai.graph.state import PipelineState
from strategist.ai.lead.memory_candidates import collect_memory_candidates
from strategist.persistence.models import User
from strategist.tests._support.built_graph import one_search_built


@pytest.mark.asyncio
async def test_auto_write_persists_the_strategy_the_turn_built(
    db_cleaner: None,
    patch_app_db_engine: None,
) -> None:
    del db_cleaner, patch_app_db_engine
    database_url = os.environ["DATABASE_URL"]
    user_id = uuid4()
    conversation_id = uuid4()

    async with async_session_factory() as session:
        session.add(User(id=user_id))
        await session.commit()

    graph, counts = one_search_built("plasmodb", "GenesByGoTerm", 12)
    state = PipelineState(
        conversation_id=conversation_id,
        user_id=user_id,
        site_id="plasmodb",
        mode="build",
        user_prompt="malaria transporters",
    )
    state.turn_markers.strategy_checked = True

    async with lifespan_memory_store(database_url) as raw_store:
        mem_store = MemoryStore(store=raw_store)
        tombstones = TombstoneRepository(session_factory=async_session_factory)
        written = await auto_write_memories(
            store=mem_store,
            tombstones=tombstones,
            user_id=state.user_id,
            candidates=collect_memory_candidates(state, graph=graph, counts=counts),
        )
        assert written >= 1
        strategies = await mem_store.list_all(user_id=user_id, kind="strategy")
        assert len(strategies) == 1
        assert strategies[0].value.site_id == "plasmodb"
