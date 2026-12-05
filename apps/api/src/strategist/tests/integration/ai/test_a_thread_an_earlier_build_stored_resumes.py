from __future__ import annotations

from typing import Any
from uuid import uuid4

import pytest
from assistant_core.conversation.checkpointer import lifespan_checkpointer
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import ChannelVersions, empty_checkpoint
from langgraph.checkpoint.serde.base import SerializerProtocol

from strategist.ai.graph.state import StrategyDomainState
from strategist.assistants.strategist_spec import (
    STRATEGIST_CHECKPOINT_TYPES,
    build_strategist_spec,
)
from strategist.platform.config import get_settings
from strategist.tests._support.stored_domains import stored_domain_blob

_STORED = "domain-with-kind-value-keys"


class _StoredDomain:
    pass


class _WritesTheStoredDomain:
    def __init__(self, serde: SerializerProtocol) -> None:
        self._serde = serde

    def dumps_typed(self, obj: Any) -> tuple[str, bytes]:
        if type(obj) is _StoredDomain:
            return stored_domain_blob(_STORED)
        return self._serde.dumps_typed(obj)

    def loads_typed(self, data: tuple[str, bytes]) -> Any:
        return self._serde.loads_typed(data)


async def _resumed(channels: dict[str, object]) -> dict[str, Any]:
    config: RunnableConfig = {
        "configurable": {"thread_id": str(uuid4()), "checkpoint_ns": ""}
    }
    checkpoint = empty_checkpoint()
    checkpoint["channel_values"] = {**channels, "domain": _StoredDomain()}
    versions: ChannelVersions = dict.fromkeys(checkpoint["channel_values"], 1)
    checkpoint["channel_versions"] = dict(versions)
    async with lifespan_checkpointer(
        get_settings().database_url, checkpoint_types=STRATEGIST_CHECKPOINT_TYPES
    ) as saver:
        reading = saver.serde
        saver.serde = _WritesTheStoredDomain(reading)
        await saver.aput(config, checkpoint, {"source": "input", "step": -1}, versions)
        saver.serde = reading
        snapshot = await build_strategist_spec().build_graph(saver).aget_state(config)
    return snapshot.values


@pytest.mark.usefixtures("patch_app_db_engine", "db_cleaner")
async def test_a_thread_an_earlier_build_stored_resumes() -> None:
    domain = (await _resumed({}))["domain"]

    assert type(domain) is StrategyDomainState
