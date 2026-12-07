from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import pytest
from assistant_core.platform.db import DBSessionFactory
from assistant_core.scratchpad.compactor import CompactorAgent, CompactorDeps
from langgraph.runtime import Runtime
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from strategist.ai.capabilities.metering import AllowanceRead
from strategist.ai.graph import nodes
from strategist.tests._support.explore_turns import explore_state
from strategist.tests._support.run_context import turn_runtime


async def test_a_spent_allowance_skips_the_notes_compaction(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    requests: list[int] = []

    def _answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        del messages, info
        requests.append(1)
        return ModelResponse(parts=[TextPart("{}")])

    async def _compact(*, agent: Callable[[], CompactorAgent], **_: Any) -> None:
        built = agent()
        with built.override(model=FunctionModel(_answer)):
            await built.run("Compact the notebook.", deps=CompactorDeps("- a note"))

    async def _resets() -> datetime:
        return datetime(2027, 1, 1, tzinfo=UTC)

    def _spent(session_factory: DBSessionFactory, *, user_id: UUID) -> AllowanceRead:
        del session_factory, user_id
        return _resets

    async def _no_turn_message(**_: Any) -> None:
        return None

    async def _charge(*_: Any, **__: Any) -> bool:
        return True

    monkeypatch.setattr(nodes, "compact_scratchpad", _compact)
    monkeypatch.setattr(nodes, "spent_allowance", _spent, raising=False)
    monkeypatch.setattr(nodes, "write_turn_message", _no_turn_message)
    monkeypatch.setattr(nodes, "charge_spend", _charge)
    chunks: list[object] = []
    state = explore_state("Find kinases")
    state.turn_markers.strategy_checked = True
    runtime = Runtime(
        context=turn_runtime(user_id=state.user_id), stream_writer=chunks.append
    )

    await nodes.finalize_turn_node(state, runtime)

    assert (requests, chunks) == ([], [])
