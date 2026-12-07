from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any

import pytest
from assistant_core.conversation.history import CLEARED_RESULT
from assistant_core.graph import approvals
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models import ModelRequestParameters, StreamedResponse
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, FunctionModel
from pydantic_ai.settings import ModelSettings
from pydantic_ai.tools import DeferredToolRequests
from pydantic_ai.toolsets.function import FunctionToolset
from pydantic_ai.ui.vercel_ai.request_types import ToolApprovalResponded
from pydantic_ai.usage import RequestUsage
from pydantic_ai_harness.compaction import (
    estimate_context_tokens,
    estimate_token_count,
)

from strategist.ai.explore.explore_agent import ExploreAgent
from strategist.ai.explore.explore_model import LeadModelContext
from strategist.ai.graph import explore_node
from strategist.domain.modes import EXPLORE_PHASE
from strategist.tests._support.explore_turns import (
    EXPLORE_PROMPT,
    explore_state,
    install_explore_doubles,
    run_explore,
)

pytestmark = pytest.mark.foreign_tool_names(
    "the Explore agent runs on a toolset of one reference read and one other read"
)

_TARGET = 20_000
_CALLS = 30
_OVERVIEW_STEP = 1
_OVERVIEW = "get_search_overview"
_PAPER = "read_paper"
_ASK = "ask_first"


def _words(tag: str, count: int) -> str:
    return " ".join(f"{tag}w{n}" for n in range(count))


def get_search_overview(search_name: str) -> str:
    return _words(search_name, 1_000)


def read_paper(paper_id: str) -> str:
    return _words(paper_id, 800)


def ask_first(question: str) -> str:
    return question


def _toolset() -> FunctionToolset[object]:
    tools: FunctionToolset[object] = FunctionToolset([get_search_overview, read_paper])
    tools.add_function(ask_first, requires_approval=True)
    return tools


def _call(step: int) -> ToolCallPart:
    if step == _OVERVIEW_STEP:
        return ToolCallPart(_OVERVIEW, {"search_name": "GenesByTaxon"}, f"c{step}")
    return ToolCallPart(_PAPER, {"paper_id": f"p{step}"}, f"c{step}")


def _is_summary(info: AgentInfo) -> bool:
    return info.instructions is not None and "summarization" in info.instructions


@dataclass
class _Recorder:
    sent: list[list[ModelMessage]] = field(default_factory=list)

    def parts(self, messages: list[ModelMessage]) -> list[TextPart | ToolCallPart]:
        self.sent.append(list(messages))
        step = len(self.sent) - 1
        return [_call(step)] if step < _CALLS else [TextPart("done")]


class _Measured(FunctionModel):
    @asynccontextmanager
    async def request_stream(
        self,
        messages: list[ModelMessage],
        model_settings: ModelSettings | None,
        model_request_parameters: ModelRequestParameters,
        run_context: Any = None,
    ) -> AsyncIterator[StreamedResponse]:
        async with super().request_stream(
            messages, model_settings, model_request_parameters, run_context
        ) as streamed:
            sent = RequestUsage(input_tokens=estimate_token_count(messages))
            streamed.usage.incr(sent)
            yield streamed


def _scripted(monkeypatch: pytest.MonkeyPatch) -> _Recorder:
    recorder = _Recorder()

    def _respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        if _is_summary(info):
            return ModelResponse(parts=[TextPart("SUMMARY")])
        return ModelResponse(parts=recorder.parts(messages))

    async def _stream(
        messages: list[ModelMessage], info: AgentInfo
    ) -> AsyncIterator[str | dict[int, DeltaToolCall]]:
        if _is_summary(info):
            yield "SUMMARY"
            return
        for index, part in enumerate(recorder.parts(messages)):
            match part:
                case TextPart(content=text):
                    yield text
                case ToolCallPart():
                    yield {
                        index: DeltaToolCall(
                            name=part.tool_name,
                            json_args=part.args_as_json_str(),
                            tool_call_id=part.tool_call_id,
                        )
                    }

    model = _Measured(_respond, stream_function=_stream, model_name="scripted")

    def _context(agent: ExploreAgent, **_settings: object) -> LeadModelContext:
        return LeadModelContext(
            override=agent.override(model=model, toolsets=[_toolset()]),
            model_id="function:scripted",
            reasoning_effort=None,
        )

    monkeypatch.setattr(explore_node, "resolve_explore_model_context", _context)
    monkeypatch.setattr(explore_node, "compaction_target", lambda _model_id: _TARGET)
    return recorder


@pytest.fixture
def recorder(monkeypatch: pytest.MonkeyPatch) -> _Recorder:
    install_explore_doubles(monkeypatch)
    return _scripted(monkeypatch)


def _returns(messages: list[ModelMessage]) -> dict[str, ToolReturnPart]:
    return {
        part.tool_call_id: part
        for message in messages
        if isinstance(message, ModelRequest)
        for part in message.parts
        if isinstance(part, ToolReturnPart)
    }


async def test_an_overview_outlives_a_long_turn(recorder: _Recorder) -> None:
    await run_explore(explore_state(EXPLORE_PROMPT))

    returns = _returns(recorder.sent[_CALLS])
    overview = returns[f"c{_OVERVIEW_STEP}"]
    assert overview.content == get_search_overview("GenesByTaxon")
    assert [
        call_id for call_id, part in returns.items() if part.content != CLEARED_RESULT
    ] == ["c1", "c27", "c28", "c29"]


def _stored_history() -> list[ModelMessage]:
    history: list[ModelMessage] = [
        ModelRequest(parts=[UserPromptPart(content="rank the vaccine candidates")])
    ]
    for step in range(27):
        call = ToolCallPart(_PAPER, {"paper_id": f"s{step}"}, f"s{step}")
        history += [
            ModelResponse(parts=[call]),
            ModelRequest(
                parts=[
                    ToolReturnPart(
                        tool_name=_PAPER,
                        content=read_paper(f"s{step}"),
                        tool_call_id=call.tool_call_id,
                    )
                ]
            ),
        ]
    return history


async def test_a_stored_history_over_the_target_is_compacted_first(
    recorder: _Recorder,
) -> None:
    asked = ToolCallPart(_ASK, {"question": "Read the account?"}, "ask-1")
    history = [*_stored_history(), ModelResponse(parts=[asked])]
    card = approvals.pending_approval(
        output=DeferredToolRequests(approvals=[asked]),
        phase=EXPLORE_PHASE,
        messages=history,
    )
    assert card is not None
    state = explore_state(
        EXPLORE_PROMPT,
        pending_approval=card,
        approval_responses={
            asked.tool_call_id: ToolApprovalResponded(id="a-1", approved=True)
        },
    )

    await run_explore(state)

    assert estimate_context_tokens(history) >= 60_000
    assert estimate_context_tokens(recorder.sent[0]) <= _TARGET
