from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

import pytest
from assistant_core.conversation.checkpointer import lifespan_checkpointer
from assistant_core.graph.turn_state import TurnState
from assistant_core.spec import AssistantSpec
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.runtime import Runtime

from strategist.platform.config import get_settings
from strategist.tests._support.second_assistant import (
    HELPER,
    HelperTurnContext,
    build_initial_state,
    build_turn_context,
)
from strategist.tests.integration.conversation._turn_harness import (
    FIRST_LABEL,
    SECOND_LABEL,
    Recorder,
    run_turn,
    seed_thread,
    silence_turn_runner,
)

_KEPT = '[{"kind": "request", "parts": []}]'


@dataclass
class _StoppedThenRead:
    seen: list[str] = field(default_factory=list)

    async def answer(
        self, state: TurnState, runtime: Runtime[HelperTurnContext]
    ) -> dict[str, Any]:
        self.seen.append(state.thread_messages_json)
        if len(self.seen) > 1:
            return {}
        try:
            runtime.context.cancel_event.set()
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            return {"thread_messages_json": _KEPT}
        return {}

    def spec(self) -> AssistantSpec:
        def _build_graph(
            checkpointer: BaseCheckpointSaver[Any],
        ) -> CompiledStateGraph[TurnState, HelperTurnContext, TurnState, TurnState]:
            graph: StateGraph[TurnState, HelperTurnContext, TurnState, TurnState] = (
                StateGraph(TurnState, context_schema=HelperTurnContext)
            )
            graph.add_node("answer", self.answer)
            graph.add_edge(START, "answer")
            graph.add_edge("answer", END)
            return graph.compile(checkpointer=checkpointer)

        return AssistantSpec(
            assistant_id=HELPER,
            build_graph=_build_graph,
            build_initial_state=build_initial_state,
            build_turn_context=build_turn_context,
            build_mock_model=Recorder().model,
        )


@pytest.fixture
async def saver(patch_app_db_engine: None) -> AsyncIterator[AsyncPostgresSaver]:
    del patch_app_db_engine
    async with lifespan_checkpointer(get_settings().database_url) as opened:
        yield opened


@pytest.fixture(autouse=True)
def _no_title_and_no_cancel_watch(monkeypatch: pytest.MonkeyPatch) -> None:
    silence_turn_runner(monkeypatch)


@pytest.mark.usefixtures("db_cleaner")
async def test_the_next_turn_reads_the_history_a_stopped_turn_kept(
    saver: AsyncPostgresSaver,
) -> None:
    graph = _StoppedThenRead()
    spec = graph.spec()
    user_id, conversation_id = await seed_thread()

    for text in (FIRST_LABEL, SECOND_LABEL):
        await run_turn(
            conversation_id=conversation_id,
            user_id=user_id,
            text=text,
            spec=spec,
            saver=saver,
        )

    assert graph.seen == ["", _KEPT]
