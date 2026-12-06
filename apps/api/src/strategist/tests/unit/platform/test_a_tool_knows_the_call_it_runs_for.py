from __future__ import annotations

import asyncio

from pydantic_ai import Agent, RunContext, Tool
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from strategist.platform.refusals import agent_capabilities
from strategist.platform.running_call import running_call_id


async def test_each_of_two_parallel_calls_reads_its_own_call_id() -> None:
    seen: dict[str, str | None] = {}
    both_started = asyncio.Event()

    async def count_search(ctx: RunContext[None], search: str) -> str:
        del ctx
        if seen:
            both_started.set()
        seen[search] = None
        await asyncio.wait_for(both_started.wait(), timeout=1)
        seen[search] = running_call_id()
        return "counted"

    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        del info
        if len(messages) > 1:
            return ModelResponse(parts=[TextPart("done")])
        return ModelResponse(
            parts=[
                ToolCallPart("count_search", {"search": "A"}, tool_call_id="call_a"),
                ToolCallPart("count_search", {"search": "B"}, tool_call_id="call_b"),
            ]
        )

    agent = Agent(
        FunctionModel(respond),
        deps_type=type(None),
        tools=[Tool(count_search)],
        capabilities=agent_capabilities([], toolsets=[]),
    )

    await agent.run("go")

    assert (seen, running_call_id()) == ({"A": "call_a", "B": "call_b"}, None)
