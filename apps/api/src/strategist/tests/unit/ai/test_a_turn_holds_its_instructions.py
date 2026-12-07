from __future__ import annotations

import json
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4

import pytest
from langgraph.runtime import Runtime
from pydantic_ai import RunContext
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    SystemPromptPart,
    TextPart,
    ToolCallPart,
    UserPromptPart,
)
from pydantic_ai.models.function import (
    AgentInfo,
    DeltaToolCall,
    DeltaToolCalls,
    FunctionModel,
)
from pydantic_ai.toolsets import FunctionToolset
from pydantic_ai.usage import UsageLimits

from strategist.ai.explore.explore_agent import ExploreAgent, build_explore_agent
from strategist.ai.explore.explore_model import LeadModelContext
from strategist.ai.graph import explore_node
from strategist.ai.graph.explore_node import make_explore_node
from strategist.ai.graph.state import PipelineState, StrategyDomainState
from strategist.ai.lead.deps import LeadDeps
from strategist.ai.single import rows
from strategist.ai.single.agent import build_single_agent
from strategist.domain.eda_parts import OpenEdaSheet
from strategist.domain.follow_ups import FINISH_LABEL, FollowUpRow, FollowUpRows
from strategist.domain.modes import SINGLE_PHASE
from strategist.tests._support.explore_turns import (
    explore_state,
    install_explore_doubles,
    update_of,
)
from strategist.tests._support.instructions import pinned_instructions
from strategist.tests._support.run_context import lead_run_context, turn_runtime
from strategist.tests._support.strategy_judge_reply import judge_reply
from strategist.tests.unit.ai._single_turns import held_strategy

_QUESTIONS = ["Why do these genes cluster together?"]
_ROWS: dict[str, Any] = {
    "changes": [
        {"label": f"Drop step {step}", "kind": "remove_step", "target_step_id": step}
        for step in ("a", "b")
    ],
    "questions": _QUESTIONS,
    "offer_finish": False,
}
_CLOSING: dict[str, tuple[str, dict[str, Any]]] = {
    "build_explore_agent": ("suggest_questions", {"questions": _QUESTIONS}),
    "build_single_agent": (
        "suggest_next_steps",
        {"changes": [], "questions": _QUESTIONS, "offer_finish": False},
    ),
}
_Call = tuple[str, dict[str, Any]]
_ROWS_HEADING = "The rows offered before this turn, which the researcher may click:"
_CHANGE = "<pyai:context"
_SHEET_HEADING = "# Open EDA filter sheet"
_WARNING = "8 tool calls left"


def _answer(messages: list[ModelMessage], calls: list[_Call]) -> Any:
    made = sum(isinstance(m, ModelResponse) for m in messages)
    if made < len(calls):
        tool, args = calls[made]
        return ToolCallPart(tool, args, tool_call_id=f"call-{made}")
    return TextPart("Done.")


def _updates(messages: list[ModelMessage]) -> list[str]:
    return [
        part.content
        for message in messages
        if isinstance(message, ModelRequest)
        for part in message.parts
        if isinstance(part, SystemPromptPart | UserPromptPart)
        and isinstance(part.content, str)
        and _CHANGE in part.content
    ]


@dataclass
class _Seen:
    calls: list[_Call]
    instructions: list[str] = field(default_factory=list)
    updates: list[list[str]] = field(default_factory=list)

    def model(self) -> FunctionModel:
        return FunctionModel(self._reply, stream_function=self._stream)

    def lead_model(self, agent: ExploreAgent, **_settings: object) -> LeadModelContext:
        return LeadModelContext(
            override=agent.override(model=self.model()),
            model_id="function:held",
            reasoning_effort=None,
        )

    def _saw(self, messages: list[ModelMessage], info: AgentInfo) -> Any:
        self.instructions.append(info.instructions or "")
        self.updates.append(_updates(messages))
        return _answer(messages, self.calls)

    def _reply(self, messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        judged = judge_reply(info)
        if judged is not None:
            return judged
        return ModelResponse(parts=[self._saw(messages, info)])

    async def _stream(
        self, messages: list[ModelMessage], info: AgentInfo
    ) -> AsyncIterator[str | DeltaToolCalls]:
        match self._saw(messages, info):
            case TextPart(content=content):
                yield content
            case ToolCallPart() as call:
                yield {
                    0: DeltaToolCall(
                        name=call.tool_name,
                        json_args=json.dumps(call.args),
                        tool_call_id=call.tool_call_id,
                    )
                }


async def _build_turn(
    monkeypatch: pytest.MonkeyPatch, domain: StrategyDomainState
) -> tuple[_Seen, StrategyDomainState]:
    seen = _Seen([("suggest_next_steps", _ROWS)])
    monkeypatch.setattr(explore_node, "resolve_explore_model_context", seen.lead_model)
    state: PipelineState = explore_state("Narrow it down").model_copy(
        update={"mode": "build", "domain": domain, "user_message_id": uuid4()}
    )
    runtime = Runtime(
        context=turn_runtime(user_id=state.user_id, strategy_session=held_strategy())
    )
    node = make_explore_node(build_agent=build_single_agent, phase=SINGLE_PHASE)
    update = update_of(await node(state, runtime=runtime))
    return seen, update["domain"]


def _section(instructions: str, heading: str) -> str:
    return instructions[instructions.index(heading) :]


async def test_rows_offered_mid_turn_leave_the_pin_and_reach_the_next_turn(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    install_explore_doubles(monkeypatch)
    monkeypatch.setattr(rows, "get_stream_writer", lambda: lambda _chunk: None)
    finish = FollowUpRow(id="r1", label=FINISH_LABEL, kind="finish")
    found = StrategyDomainState(follow_ups=FollowUpRows().replaced_by([finish]))

    first, after = await _build_turn(monkeypatch, found)
    second, _ = await _build_turn(monkeypatch, after)

    assert len(first.instructions) == 2
    assert first.instructions[1] == first.instructions[0]
    assert _section(first.instructions[0], _ROWS_HEADING).startswith(
        f"{_ROWS_HEADING}\n- {FINISH_LABEL}"
    )
    assert first.updates == [[], []]
    assert _section(second.instructions[0], _ROWS_HEADING).startswith(
        f"{_ROWS_HEADING}\n- Drop step a\n- Drop step b"
    )


def _sheet_tools() -> FunctionToolset[LeadDeps]:
    toolset = FunctionToolset[LeadDeps]()

    @toolset.tool
    def open_a_sheet(ctx: RunContext[LeadDeps]) -> str:
        ctx.deps.state.domain.pin_eda_sheet(OpenEdaSheet(dataset_id="DS_held"))
        return "Opened."

    return toolset


@pytest.mark.parametrize(
    "build", [build_explore_agent, build_single_agent], ids=lambda b: b.__name__
)
async def test_a_sheet_opened_mid_turn_follows_the_call(
    build: Callable[[], ExploreAgent], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(rows, "get_stream_writer", lambda: lambda _chunk: None)
    seen = _Seen([("open_a_sheet", {}), _CLOSING[build.__name__]])
    agent = build()
    deps = lead_run_context().deps

    toolsets = [*agent.toolsets, _sheet_tools()]
    with agent.override(model=seen.model(), toolsets=toolsets):
        await agent.run("Open the sheet", deps=deps)

    assert len(seen.instructions) == 3
    assert seen.instructions[1:] == [seen.instructions[0]] * 2
    assert _SHEET_HEADING not in seen.instructions[0]
    [update] = seen.updates[1]
    assert f"{_SHEET_HEADING}\n" in update
    assert "DS_held" in update


_SHARED_PINS = [
    "pinned_user_memories",
    "pinned_memory_index",
    "pinned_user_prompt",
    "pinned_linked_pages",
    "pinned_eda_sheet",
    "pinned_research_reads",
    "pinned_gene_record_rule",
    "pinned_unreadable_strategy",
    "pinned_off_topic_redirect",
    "pinned_limit_warning",
]
_PINS: dict[str, list[str]] = {
    "build_explore_agent": _SHARED_PINS,
    "build_single_agent": [
        *_SHARED_PINS,
        "pinned_open_rows",
        "pinned_row_outcome",
        "pinned_picked_reading",
    ],
}


@pytest.mark.parametrize(
    "build", [build_explore_agent, build_single_agent], ids=lambda b: b.__name__
)
def test_each_agent_pins_its_sections(build: Callable[[], ExploreAgent]) -> None:
    pins = [name for name in pinned_instructions(build()) if name.startswith("pinned_")]

    assert pins == _PINS[build.__name__]


def _reads() -> FunctionToolset[LeadDeps]:
    toolset = FunctionToolset[LeadDeps]()

    @toolset.tool
    def read_a_page(ctx: RunContext[LeadDeps]) -> str:
        del ctx
        return "Read."

    return toolset


@pytest.mark.parametrize(
    "build", [build_explore_agent, build_single_agent], ids=lambda b: b.__name__
)
async def test_the_limit_warning_arrives_once_near_the_limit(
    build: Callable[[], ExploreAgent], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(rows, "get_stream_writer", lambda: lambda _chunk: None)
    reads: list[_Call] = [("read_a_page", {})] * 74
    seen = _Seen([*reads, _CLOSING[build.__name__]])
    agent = build()

    with agent.override(model=seen.model(), toolsets=[*agent.toolsets, _reads()]):
        await agent.run(
            "Read every page",
            deps=lead_run_context().deps,
            usage_limits=UsageLimits(request_limit=None),
        )

    warned = [
        index
        for index, updates in enumerate(seen.updates)
        if any(_WARNING in update for update in updates)
    ]
    assert warned[0] == 72
    assert all(
        sum(_WARNING in update for update in seen.updates[index]) == 1
        for index in warned
    )
    assert seen.instructions[-1] == seen.instructions[0]
