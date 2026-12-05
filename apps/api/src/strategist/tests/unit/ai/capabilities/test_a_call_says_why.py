from __future__ import annotations

from typing import Any

from assistant_core.graph.tool_summary import truncate_summary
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

from strategist.ai.capabilities.tool_reasons import (
    REASON_FIELD,
    ToolReasons,
    reason_of,
)
from strategist.ai.explore.explore_agent import build_explore_agent
from strategist.ai.single.agent import build_single_agent
from strategist.tests._support.tool_names import tool_parameters

_EXPRESSION = "pfal=0 AND tgon>=1 OR pfal=1 AND tgon>=2 OR pfal=111 AND tgon>=112"
_ROOT: dict[str, Any] = {
    "searchName": "GroupsByPhyleticPattern",
    "parameters": {"phyletic_expression": _EXPRESSION},
}
_DESCRIPTION = "Orthogroups with more proteins in Toxoplasma gondii ME49 than Plasmodium falciparum 3D7"


def _agent(calls: list[dict[str, Any]], ran: list[dict[str, Any]]) -> Agent[None, str]:
    async def count_search(ctx: RunContext[None], search: str) -> str:
        del ctx
        ran.append({"search": search})
        return "counted"

    async def read_gene_record(ctx: RunContext[None], gene: str) -> str:
        del ctx
        ran.append({"gene": gene})
        return "read"

    async def build_strategy(
        ctx: RunContext[None], root: dict[str, Any], description: str = ""
    ) -> str:
        del ctx
        ran.append({"root": root, "description": description})
        return "built"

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
        tools=[Tool(count_search), Tool(read_gene_record), Tool(build_strategy)],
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


def test_no_tool_requires_a_reason() -> None:
    schemas = _schemas(_agent([], []))

    assert [
        (name, REASON_FIELD in schema.get("required", []))
        for name, schema in sorted(schemas.items())
    ] == [
        ("build_strategy", False),
        ("count_search", False),
        ("read_gene_record", False),
    ]


def test_the_reason_comes_before_every_argument_of_the_tool() -> None:
    schema = _schemas(_agent([], []))["build_strategy"]

    assert list(schema["properties"]) == [REASON_FIELD, "root", "description"]


def test_a_build_that_ends_on_its_description_with_no_reason_runs() -> None:
    ran: list[dict[str, Any]] = []
    agent = _agent(
        [
            {
                "tool": "build_strategy",
                "args": {"root": _ROOT, "description": _DESCRIPTION},
            }
        ],
        ran,
    )

    result = agent.run_sync("go")

    assert (_retries(result.all_messages()), ran) == (
        [],
        [{"root": _ROOT, "description": _DESCRIPTION}],
    )


def test_a_reason_that_names_a_strain_with_digits_runs() -> None:
    ran: list[dict[str, Any]] = []
    agent = _agent(
        [
            {
                "tool": "count_search",
                "args": {
                    "search": "GenesByTaxon",
                    "reason": "Resolve ME49 genome code",
                },
            }
        ],
        ran,
    )

    result = agent.run_sync("go")

    assert (_retries(result.all_messages()), ran) == ([], [{"search": "GenesByTaxon"}])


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


def test_a_reason_longer_than_a_line_runs() -> None:
    ran: list[dict[str, Any]] = []
    agent = _agent(
        [{"tool": "count_search", "args": {"search": "A", "reason": "x" * 81}}],
        ran,
    )

    result = agent.run_sync("go")

    assert (_retries(result.all_messages()), ran) == ([], [{"search": "A"}])


def test_a_reason_that_is_not_text_runs() -> None:
    ran: list[dict[str, Any]] = []
    agent = _agent(
        [{"tool": "count_search", "args": {"search": "A", "reason": 479}}],
        ran,
    )

    result = agent.run_sync("go")

    assert (_retries(result.all_messages()), ran) == ([], [{"search": "A"}])


def test_the_schema_states_a_line_and_no_digit_ban() -> None:
    reason = _schemas(_agent([], []))["build_strategy"]["properties"][REASON_FIELD]

    assert (reason["type"], reason["maxLength"], "pattern" in reason) == (
        "string",
        80,
        False,
    )


def test_no_tool_takes_a_parameter_the_reason_would_cover() -> None:
    held = tool_parameters()

    assert [name for name, own in held.items() if REASON_FIELD in own] == []


def test_the_work_line_reads_a_reason_as_one_line_of_text() -> None:
    assert [
        reason_of({"search": "A", REASON_FIELD: "Resolve ME49 genome code"}),
        reason_of({REASON_FIELD: "x" * 81}),
        reason_of({REASON_FIELD: 479}),
        reason_of({REASON_FIELD: None}),
        reason_of({"search": "A"}),
    ] == [
        "Resolve ME49 genome code",
        truncate_summary("x" * 81, limit=80),
        "",
        "",
        "",
    ]
