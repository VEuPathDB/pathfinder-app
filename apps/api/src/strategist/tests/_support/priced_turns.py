from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from pydantic_ai import RunContext
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models import ModelRequestParameters, StreamedResponse
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, FunctionModel
from pydantic_ai.settings import ModelSettings
from pydantic_ai.toolsets import FunctionToolset
from pydantic_ai.usage import RequestUsage

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.single.model import LeadModelContext
from strategist.ai.single.shared_pins import ExploreAgent
from strategist.domain.follow_ups import RowOffer
from strategist.tests._support.strategy_judge_reply import judge_reply

REQUEST_COST = Decimal("0.01")
ASKED = ToolCallPart(
    "suggest_next_steps",
    {
        "changes": [],
        "questions": ["Which of these genes are expressed in blood stages?"],
        "offer_finish": False,
    },
    tool_call_id="asked",
)
ASK = ToolCallPart("ask_first", {"question": "Read the account?"}, "ask-1")


def read_call(call_id: str) -> ToolCallPart:
    return ToolCallPart("read_overview", {"search_name": "GenesBySignalP"}, call_id)


class _PricedModel(FunctionModel):
    @asynccontextmanager
    async def request_stream(
        self,
        messages: list[ModelMessage],
        model_settings: ModelSettings | None,
        model_request_parameters: ModelRequestParameters,
        run_context: RunContext[Any] | None = None,
    ) -> AsyncIterator[StreamedResponse]:
        async with super().request_stream(
            messages, model_settings, model_request_parameters, run_context
        ) as streamed:
            streamed.usage.incr(RequestUsage(input_tokens=100, cost=REQUEST_COST))
            yield streamed


@dataclass
class PricedPlay:
    steps: list[ToolCallPart] = field(default_factory=list)
    requests: int = 0
    sent: list[list[ModelMessage]] = field(default_factory=list)
    reads: int = 0
    hold_at: int = 0
    held: asyncio.Event = field(default_factory=asyncio.Event)

    async def read_overview(self, search_name: str) -> str:
        self.reads += 1
        if self.reads == self.hold_at:
            self.held.set()
            await asyncio.Event().wait()
        return f"{search_name} takes organism"

    def ask_first(self, question: str) -> str:
        return question

    def suggest_next_steps(
        self,
        ctx: RunContext[LeadDeps],
        changes: list[dict[str, Any]],
        questions: list[str] | None = None,
        *,
        offer_finish: bool,
    ) -> str:
        del changes, offer_finish
        store = ctx.deps.state.domain.follow_ups
        ctx.deps.state.domain.follow_ups = store.offered(
            RowOffer(questions=tuple(questions or ()))
        )
        ctx.deps.state.turn_markers.rows_offered = True
        return "Stored."

    def _toolset(self) -> FunctionToolset[LeadDeps]:
        tools = FunctionToolset[LeadDeps]([self.read_overview])
        tools.add_function(self.ask_first, requires_approval=True)
        tools.add_function(self.suggest_next_steps, takes_ctx=True)
        return tools

    def _next(self, messages: list[ModelMessage]) -> TextPart | ToolCallPart:
        self.requests += 1
        self.sent.append(list(messages))
        return self.steps.pop(0) if self.steps else TextPart("Here is what I found.")

    def _respond(self, messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        return judge_reply(info) or ModelResponse(parts=[self._next(messages)])

    async def _stream(
        self, messages: list[ModelMessage], info: AgentInfo
    ) -> AsyncIterator[str | dict[int, DeltaToolCall]]:
        del info
        match self._next(messages):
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

    def seat(self, model_id: str) -> Callable[..., LeadModelContext]:
        def _context(agent: ExploreAgent, **_settings: object) -> LeadModelContext:
            model = _PricedModel(self._respond, stream_function=self._stream)
            return LeadModelContext(
                override=agent.override(model=model, toolsets=[self._toolset()]),
                model_id=model_id,
                reasoning_effort=None,
            )

        return _context
