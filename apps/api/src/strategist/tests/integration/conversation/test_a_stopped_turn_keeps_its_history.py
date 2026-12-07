from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

import pytest
from assistant_core.conversation.checkpointer import lifespan_checkpointer
from assistant_core.graph.thread_history import thread_history
from assistant_core.graph.turn_state import TurnState
from assistant_core.platform import db
from assistant_core.spec import AssistantSpec
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.runtime import Runtime
from langgraph.types import Command
from pydantic_ai import Agent
from pydantic_ai.messages import (
    ModelMessage,
    ModelMessagesTypeAdapter,
    ModelRequest,
    ModelResponse,
    TextPart,
    UserPromptPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel

from strategist.ai.conversation.turn_stop import STOPPED_TURN_NOTE
from strategist.assistants.strategist_spec import build_strategist_spec
from strategist.persistence.repositories.conversation import ConversationRepository
from strategist.persistence.repositories.conversation_update import ConversationUpdate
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
from strategist.tests.integration.persistence._strategy_shapes import four_step_ast

_KEPT = ModelMessagesTypeAdapter.dump_json(
    [
        ModelRequest(parts=[UserPromptPart(content=FIRST_LABEL)]),
        ModelResponse(parts=[TextPart(content="Noted.")]),
    ]
).decode()


async def _write_a_strategy(conversation_id: UUID) -> None:
    async with db.async_session_factory() as session:
        await ConversationRepository(session).update_conversation(
            conversation_id,
            ConversationUpdate(
                strategy_ast=four_step_ast(),
                record_type=None,
                step_count=4,
                wdk_strategy_id=None,
                wdk_strategy_id_set=True,
            ),
        )
        await session.commit()


def _texts(messages: list[ModelMessage]) -> list[str]:
    return [
        str(part.content)
        for message in messages
        for part in message.parts
        if isinstance(part, TextPart | UserPromptPart)
    ]


@dataclass
class _StoppedThenRead:
    writes: bool
    keeps: bool = True
    opened: list[list[ModelMessage]] = field(default_factory=list)

    def _first_request(
        self, messages: list[ModelMessage], info: AgentInfo
    ) -> ModelResponse:
        del info
        self.opened.append(list(messages))
        return ModelResponse(parts=[TextPart(content="Read.")])

    async def answer(
        self, state: TurnState, runtime: Runtime[HelperTurnContext]
    ) -> Command[Any]:
        if state.thread_messages_json:
            await Agent(FunctionModel(self._first_request)).run(
                state.user_prompt,
                message_history=thread_history(state.thread_messages_json),
            )
            return Command(goto=END)
        if self.writes:
            await _write_a_strategy(state.conversation_id)
        try:
            runtime.context.cancel_event.set()
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            if not self.keeps:
                raise
            return Command(goto=END, update={"thread_messages_json": _KEPT})
        return Command(goto=END)

    def spec(self) -> AssistantSpec:
        def _build_graph(
            checkpointer: BaseCheckpointSaver[Any],
        ) -> CompiledStateGraph[TurnState, HelperTurnContext, TurnState, TurnState]:
            graph: StateGraph[TurnState, HelperTurnContext, TurnState, TurnState] = (
                StateGraph(TurnState, context_schema=HelperTurnContext)
            )
            graph.add_node("answer", self.answer)
            graph.add_edge(START, "answer")
            return graph.compile(checkpointer=checkpointer)

        strategist = build_strategist_spec()
        return AssistantSpec(
            assistant_id=HELPER,
            build_graph=_build_graph,
            build_initial_state=build_initial_state,
            build_turn_context=build_turn_context,
            build_mock_model=Recorder().model,
            turn_prologue=strategist.turn_prologue,
            turn_cancel=strategist.turn_cancel,
        )


@pytest.fixture
async def saver(patch_app_db_engine: None) -> AsyncIterator[AsyncPostgresSaver]:
    del patch_app_db_engine
    async with lifespan_checkpointer(get_settings().database_url) as opened:
        yield opened


@pytest.fixture(autouse=True)
def _no_title_and_no_cancel_watch(monkeypatch: pytest.MonkeyPatch) -> None:
    silence_turn_runner(monkeypatch)


async def _second_turn_opens_on(
    graph: _StoppedThenRead, saver: AsyncPostgresSaver
) -> list[str]:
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
    [opened] = graph.opened
    return _texts(opened)


@pytest.mark.usefixtures("db_cleaner")
async def test_a_stop_that_undid_a_write_says_so_to_the_next_turn(
    saver: AsyncPostgresSaver,
) -> None:
    opened = await _second_turn_opens_on(_StoppedThenRead(writes=True), saver)

    assert opened == [FIRST_LABEL, "Noted.", STOPPED_TURN_NOTE, SECOND_LABEL]


@pytest.mark.usefixtures("db_cleaner")
async def test_a_stop_that_wrote_nothing_adds_no_note(
    saver: AsyncPostgresSaver,
) -> None:
    opened = await _second_turn_opens_on(_StoppedThenRead(writes=False), saver)

    assert opened == [FIRST_LABEL, "Noted.", SECOND_LABEL]


@pytest.mark.usefixtures("db_cleaner")
async def test_a_stop_before_any_history_keeps_its_prompt_before_the_note(
    saver: AsyncPostgresSaver,
) -> None:
    opened = await _second_turn_opens_on(
        _StoppedThenRead(writes=True, keeps=False), saver
    )

    assert opened == [FIRST_LABEL, STOPPED_TURN_NOTE, SECOND_LABEL]
