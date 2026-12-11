from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID, uuid4

import pytest
from assistant_core.graph.thread_history import thread_history
from assistant_core.graph.turn_state import DurableDeferral
from langgraph.types import Command
from pydantic_ai import CallDeferred, RunContext
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models.function import AgentInfo, DeltaToolCall
from pydantic_ai.toolsets import AbstractToolset, FunctionToolset

from strategist.ai.graph import explore_node
from strategist.ai.graph.state import PipelineState
from strategist.ai.lead.deps import LeadDeps
from strategist.ai.single import rows
from strategist.ai.single.model import LeadModelContext
from strategist.ai.single.shared_pins import ExploreAgent
from strategist.tests._support.explore_turns import (
    explore_state,
    install_explore_doubles,
    update_of,
)
from strategist.tests._support.strategy_judge_reply import judge_reply
from strategist_scripted.models.measured import MeasuredModel

OVERVIEW = "get_search_overview"
PAPER = "read_paper"
ASK = "ask_first"
CRUNCH = "crunch"
REPLY = "Here is what I found."
QUESTIONS = ["Which of these genes are expressed in blood stages?"]
ASKED = ToolCallPart(
    "suggest_next_steps",
    {"changes": [], "questions": QUESTIONS, "offer_finish": False},
    tool_call_id="asked",
)


def overview_call(call_id: str) -> ToolCallPart:
    return ToolCallPart(OVERVIEW, {"search_name": f"Genes{call_id}"}, call_id)


@dataclass
class Reads:
    calls: int = 0
    hold_at: int = 0
    held: asyncio.Event = field(default_factory=asyncio.Event)
    task: UUID = field(default_factory=uuid4)

    async def get_search_overview(self, search_name: str) -> str:
        self.calls += 1
        if self.calls == self.hold_at:
            self.held.set()
            await asyncio.Event().wait()
        return f"{search_name} takes organism and signalp_version"

    def read_paper(self, paper_id: str) -> str:
        return " ".join(f"{paper_id}w{n}" for n in range(800))

    def ask_first(self, question: str) -> str:
        return question

    async def crunch(self, ctx: RunContext[LeadDeps], samples: str) -> str:
        del samples
        if ctx.tool_call_id is None:
            pytest.fail("a model's tool call carries its id")
        ctx.deps.durable_deferrals[ctx.tool_call_id] = DurableDeferral(
            task_id=self.task, tool_name=CRUNCH
        )
        raise CallDeferred

    def suggest_next_steps(
        self,
        ctx: RunContext[LeadDeps],
        changes: list[dict[str, Any]],
        questions: list[str],
        *,
        offer_finish: bool,
    ) -> str:
        del changes, questions, offer_finish
        ctx.deps.state.turn_markers.rows_offered = True
        return "Stored."

    def toolset(self) -> FunctionToolset[LeadDeps]:
        tools = FunctionToolset[LeadDeps]([self.get_search_overview, self.read_paper])
        tools.add_function(self.ask_first, requires_approval=True)
        tools.add_function(self.crunch, takes_ctx=True)
        tools.add_function(self.suggest_next_steps, takes_ctx=True)
        return tools


@dataclass
class Played:
    steps: list[ToolCallPart] = field(default_factory=list)
    sent: list[list[ModelMessage]] = field(default_factory=list)
    instructions: list[str] = field(default_factory=list)
    starts: list[int] = field(default_factory=list)

    def play(self, *steps: ToolCallPart) -> None:
        self.steps = list(steps)
        self.starts.append(len(self.sent))

    def opened(self, turn: int) -> list[ModelMessage]:
        return self.sent[self.starts[turn]]

    def _next(self, messages: list[ModelMessage], info: AgentInfo) -> Any:
        self.sent.append(list(messages))
        self.instructions.append(info.instructions or "")
        return self.steps.pop(0) if self.steps else TextPart(REPLY)

    def _respond(self, messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        judged = judge_reply(info)
        if judged is not None:
            return judged
        return ModelResponse(parts=[self._next(messages, info)])

    async def _stream(
        self, messages: list[ModelMessage], info: AgentInfo
    ) -> AsyncIterator[str | dict[int, DeltaToolCall]]:
        match self._next(messages, info):
            case TextPart(content=text):
                yield text
            case ToolCallPart() as call:
                yield {
                    0: DeltaToolCall(
                        name=call.tool_name,
                        json_args=call.args_as_json_str(),
                        tool_call_id=call.tool_call_id,
                    )
                }

    def model(self) -> MeasuredModel:
        return MeasuredModel(self._respond, self._stream, model_name="played")

    def seat(
        self, toolsets: list[AbstractToolset[LeadDeps]] | None = None
    ) -> Callable[..., LeadModelContext]:
        def _context(agent: ExploreAgent, **_settings: object) -> LeadModelContext:
            override = (
                agent.override(model=self.model())
                if toolsets is None
                else agent.override(model=self.model(), toolsets=toolsets)
            )
            return LeadModelContext(
                override=override, model_id="function:played", reasoning_effort=None
            )

        return _context


def play_turns(monkeypatch: pytest.MonkeyPatch) -> Played:
    install_explore_doubles(monkeypatch)
    monkeypatch.setattr(rows, "get_stream_writer", lambda: lambda _chunk: None)
    return Played()


def read_turns(monkeypatch: pytest.MonkeyPatch, played: Played) -> Reads:
    tools = Reads()
    monkeypatch.setattr(
        explore_node, "resolve_explore_model_context", played.seat([tools.toolset()])
    )
    return tools


def returned(messages: list[ModelMessage]) -> list[str]:
    return [
        part.tool_call_id
        for message in messages
        if isinstance(message, ModelRequest)
        for part in message.parts
        if isinstance(part, ToolReturnPart)
    ]


def called(messages: list[ModelMessage]) -> list[str]:
    return [
        part.tool_name
        for message in messages
        if isinstance(message, ModelResponse)
        for part in message.parts
        if isinstance(part, ToolCallPart)
    ]


def texts(messages: list[ModelMessage]) -> str:
    return " ".join(
        part.content
        for message in messages
        for part in message.parts
        if isinstance(part, TextPart | UserPromptPart) and isinstance(part.content, str)
    )


def stored_of(command: Command[Any]) -> list[ModelMessage]:
    return thread_history(update_of(command)["thread_messages_json"]) or []


def next_turn(prompt: str, before: Command[Any], **fields: Any) -> PipelineState:
    return explore_state(
        prompt, thread_messages_json=update_of(before)["thread_messages_json"], **fields
    )


def unpaired(messages: list[ModelMessage]) -> list[str]:
    after = [*messages[1:], ModelRequest(parts=[])]
    return [
        call.tool_call_id
        for message, following in zip(messages, after, strict=True)
        if isinstance(message, ModelResponse)
        for call in message.tool_calls
        if call.tool_call_id not in returned([following])
    ]


def asked_by(call_id: str) -> ToolCallPart:
    return ToolCallPart(
        "suggest_next_steps",
        {"changes": [], "questions": QUESTIONS, "offer_finish": False},
        tool_call_id=call_id,
    )
