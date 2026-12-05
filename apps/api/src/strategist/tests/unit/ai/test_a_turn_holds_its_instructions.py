from __future__ import annotations

import json
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4

import pytest
from assistant_core.capabilities.stable_instructions import SECTION_UPDATE_LEAD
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
from strategist.tests._support.run_context import lead_run_context, turn_runtime
from strategist.tests._support.strategy_judge_reply import judge_reply
from strategist.tests.unit.ai._single_turns import held_strategy

_ROWS: dict[str, Any] = {
    "rows": [
        {"label": f"Drop step {step}", "kind": "remove_step", "target_step_id": step}
        for step in ("a", "b")
    ],
    "offer_finish": False,
}
_ROWS_HEADING = "The rows under your last reply, which the researcher may click:"
_SHEET_HEADING = "# Open EDA filter sheet"


def _answer(messages: list[ModelMessage], tool: str, args: dict[str, Any]) -> Any:
    if not any(isinstance(m, ModelResponse) for m in messages):
        return ToolCallPart(tool, args, tool_call_id="call-1")
    return TextPart("Done.")


def _updates(messages: list[ModelMessage]) -> list[str]:
    return [
        part.content
        for message in messages
        if isinstance(message, ModelRequest)
        for part in message.parts
        if isinstance(part, SystemPromptPart | UserPromptPart)
        and isinstance(part.content, str)
        and SECTION_UPDATE_LEAD in part.content
    ]


@dataclass
class _Seen:
    tool: str
    args: dict[str, Any]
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
        return _answer(messages, self.tool, self.args)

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
    seen = _Seen("suggest_next_steps", _ROWS)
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


async def test_rows_offered_mid_turn_follow_the_call_and_reach_the_next_turn(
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
    assert first.updates[0] == []
    [update] = first.updates[1]
    assert f"{_ROWS_HEADING}\n- Drop step a\n- Drop step b" in update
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


@pytest.mark.parametrize("build", [build_explore_agent, build_single_agent])
async def test_a_sheet_opened_mid_turn_follows_the_call(
    build: Callable[[], ExploreAgent],
) -> None:
    seen = _Seen("open_a_sheet", {})
    agent = build()
    deps = lead_run_context().deps

    toolsets = [*agent.toolsets, _sheet_tools()]
    with agent.override(model=seen.model(), toolsets=toolsets):
        await agent.run("Open the sheet", deps=deps)

    assert len(seen.instructions) == 2
    assert seen.instructions[1] == seen.instructions[0]
    assert _SHEET_HEADING not in seen.instructions[0]
    [update] = seen.updates[1]
    assert f"{_SHEET_HEADING}\n" in update
    assert "DS_held" in update
