from __future__ import annotations

from typing import Any

from pydantic_ai import Agent, RunContext, Tool
from pydantic_ai.capabilities.abstract import AbstractCapability
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.toolsets import FunctionToolset, WrapperToolset

from strategist.ai.audit.auditor import build_auditor_agent
from strategist.ai.capabilities.tool_reasons import REASON_FIELD, ToolReasons
from strategist.ai.explore.explore_agent import build_explore_agent
from strategist.ai.single.agent import build_single_agent


def _agent(calls: list[dict[str, Any]], ran: list[dict[str, Any]]) -> Agent[None, str]:
    async def count_search(ctx: RunContext[None], search: str) -> str:
        del ctx
        ran.append({"search": search})
        return "counted"

    async def read_gene_record(ctx: RunContext[None], gene: str) -> str:
        del ctx
        ran.append({"gene": gene})
        return "read"

    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        del info
        made = sum(isinstance(m, ModelResponse) for m in messages)
        if made < len(calls):
            call = calls[made]
            return ModelResponse(
                parts=[
                    ToolCallPart(call["tool"], call["args"], tool_call_id=f"c{made}")
                ]
            )
        return ModelResponse(parts=[TextPart("done")])

    return Agent(
        FunctionModel(respond),
        deps_type=type(None),
        tools=[Tool(count_search), Tool(read_gene_record)],
        capabilities=[ToolReasons[None]()],
    )


def _schemas(agent: Agent[None, str]) -> dict[str, dict[str, Any]]:
    seen: dict[str, dict[str, Any]] = {}

    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        del messages
        seen.update({t.name: t.parameters_json_schema for t in info.function_tools})
        return ModelResponse(parts=[TextPart("done")])

    agent.run_sync("go", model=FunctionModel(respond))
    return seen


def _retries(messages: list[ModelMessage]) -> list[str]:
    return [
        str(part.content)
        for message in messages
        if isinstance(message, ModelRequest)
        for part in message.parts
        if isinstance(part, ToolReturnPart) and part.outcome != "success"
    ]


def test_a_search_requires_a_reason_and_a_read_takes_one() -> None:
    schemas = _schemas(_agent([], []))

    assert (
        "reason" in schemas["count_search"]["required"],
        "reason" in schemas["read_gene_record"].get("required", []),
        schemas["read_gene_record"]["properties"]["reason"]["type"],
    ) == (True, False, "string")


def test_a_search_with_no_reason_is_sent_back_and_runs_with_one() -> None:
    ran: list[dict[str, Any]] = []
    agent = _agent(
        [
            {"tool": "count_search", "args": {"search": "GenesByTaxon"}},
            {
                "tool": "count_search",
                "args": {"search": "GenesByTaxon", "reason": "to size the organism"},
            },
        ],
        ran,
    )

    result = agent.run_sync("go")

    assert (len(_retries(result.all_messages())), ran) == (
        1,
        [{"search": "GenesByTaxon"}],
    )


def test_a_reason_that_states_a_number_is_sent_back() -> None:
    ran: list[dict[str, Any]] = []
    agent = _agent(
        [
            {"tool": "count_search", "args": {"search": "A", "reason": "to find 479"}},
            {"tool": "count_search", "args": {"search": "A", "reason": "to size it"}},
        ],
        ran,
    )

    result = agent.run_sync("go")

    [retry] = _retries(result.all_messages())
    assert ("digit" in retry, ran) == (True, [{"search": "A"}])


def test_a_read_with_no_reason_runs() -> None:
    ran: list[dict[str, Any]] = []
    agent = _agent([{"tool": "read_gene_record", "args": {"gene": "G1"}}], ran)

    result = agent.run_sync("go")

    assert (_retries(result.all_messages()), ran) == ([], [{"gene": "G1"}])


def _asks_why(agent: Agent[Any, Any]) -> int:
    leaves: list[AbstractCapability[Any]] = []
    agent.root_capability.apply(leaves.append)
    return sum(isinstance(leaf, ToolReasons) for leaf in leaves)


def test_explore_and_build_each_ask_their_calls_why() -> None:
    assert [_asks_why(build_explore_agent()), _asks_why(build_single_agent())] == [1, 1]


def test_a_reason_longer_than_a_line_is_sent_back() -> None:
    ran: list[dict[str, Any]] = []
    agent = _agent(
        [
            {"tool": "count_search", "args": {"search": "A", "reason": "x" * 81}},
            {"tool": "count_search", "args": {"search": "A", "reason": "to size it"}},
        ],
        ran,
    )

    result = agent.run_sync("go")

    assert (len(_retries(result.all_messages())), ran) == (1, [{"search": "A"}])


def test_the_schema_states_the_limits_the_check_holds() -> None:
    reason = _schemas(_agent([], []))["count_search"]["properties"]["reason"]

    assert (reason["maxLength"], reason["pattern"]) == (80, "^\\D*$")


def _own_parameters(agent: Agent[Any, Any]) -> dict[str, list[str]]:
    held: dict[str, list[str]] = {}
    for held_toolset in agent.toolsets:
        toolset = held_toolset
        while isinstance(toolset, WrapperToolset):
            toolset = toolset.wrapped
        if isinstance(toolset, FunctionToolset):
            for name, tool in toolset.tools.items():
                schema = tool.tool_def.parameters_json_schema
                held[name] = sorted(schema.get("properties", {}))
    return held


def test_no_tool_takes_a_parameter_the_reason_would_cover() -> None:
    agents: list[Agent[Any, Any]] = [
        build_explore_agent(),
        build_single_agent(),
        build_auditor_agent(),
    ]
    held = {
        name: own for agent in agents for name, own in _own_parameters(agent).items()
    }

    assert [name for name, own in held.items() if REASON_FIELD in own] == []
