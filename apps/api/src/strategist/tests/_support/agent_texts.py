from __future__ import annotations

import functools
import inspect
import json
from collections.abc import Callable, Iterator, Mapping
from typing import Any, NamedTuple, get_args, get_type_hints

from pydantic import BaseModel
from pydantic_ai import Agent, NativeOutput, Tool
from pydantic_ai.capabilities.abstract import AbstractCapability
from pydantic_ai.toolsets import AbstractToolset, FunctionToolset, WrapperToolset

from strategist.ai.agents.compactor import _COMPACTOR_INSTRUCTIONS
from strategist.ai.audit.auditor import build_auditor_agent
from strategist.ai.audit.review import build_reviewer_agent
from strategist.ai.audit.synthesis import build_synthesis_agent
from strategist.ai.conversation.title_generator import _TITLE_INSTRUCTIONS
from strategist.ai.graph._plan_execute_planner import (
    PLANNER_INSTRUCTIONS,
    REVIEW_INSTRUCTIONS,
)
from strategist.ai.single.agent import build_single_agent
from strategist.ai.single.check_strategy import JUDGE_INSTRUCTIONS
from strategist.ai.single.follow_up_generator import _FOLLOW_UP_INSTRUCTIONS
from strategist.tests._support.literal_reach import Literal, all_literals, reach
from strategist.tests._support.sub_agents import agent_tool_names
from strategist.tests._support.tool_names import held_tool_names


class AgentSite(NamedTuple):
    qualname: str
    role: str
    build: Callable[[], Agent[Any, Any]] | None
    texts: Callable[[], list[str]]


BUILT: Mapping[str, Callable[[], Agent[Any, Any]]] = {
    "single": build_single_agent,
    "auditor": build_auditor_agent,
    "reviewer": build_reviewer_agent,
    "synthesis": build_synthesis_agent,
}


def _outputs(output_type: object) -> Iterator[type[BaseModel]]:
    match output_type:
        case list() | tuple():
            for each in output_type:
                yield from _outputs(each)
        case NativeOutput(outputs=outputs):
            yield from _outputs(outputs)
        case type() if issubclass(output_type, BaseModel):
            yield output_type
        case _:
            return


def _function_tools(toolset: AbstractToolset[Any]) -> dict[str, Tool[Any]]:
    while isinstance(toolset, WrapperToolset):
        toolset = toolset.wrapped
    return dict(toolset.tools) if isinstance(toolset, FunctionToolset) else {}


def held_tools(agent: Agent[Any, Any]) -> dict[str, Tool[Any]]:
    held = agent_tool_names(agent)
    return {
        name: tool
        for toolset in agent.toolsets
        for name, tool in _function_tools(toolset).items()
        if name in held
    }


def _gated(tool: Tool[Any]) -> bool:
    if tool.prepare is None:
        return False
    return type(None) in get_args(get_type_hints(tool.prepare).get("return"))


def held_on_every_site(agent: Agent[Any, Any]) -> frozenset[str]:
    gated = {name for name, tool in held_tools(agent).items() if _gated(tool)}
    return held_tool_names(agent) - gated


def static_texts(role: str, agent: Agent[Any, Any]) -> list[str]:
    texts = [
        sourced.instruction
        for sourced in agent._instructions
        if isinstance(sourced.instruction, str)
    ]
    for tool in held_tools(agent).values():
        texts.append(tool.description or "")
        texts.append(json.dumps(tool.tool_def.parameters_json_schema))
    texts.extend(
        json.dumps(model.model_json_schema()) for model in _outputs(agent.output_type)
    )
    return texts


def _built_site(role: str, qualname: str) -> AgentSite:
    build = BUILT[role]
    return AgentSite(qualname, role, build, lambda: static_texts(role, build()))


AGENT_SITES: tuple[AgentSite, ...] = (
    _built_site("single", "strategist.ai.single.agent.build_single_agent"),
    _built_site("auditor", "strategist.ai.audit.auditor.build_auditor_agent"),
    _built_site("reviewer", "strategist.ai.audit.review._reviewer_agent"),
    _built_site("synthesis", "strategist.ai.audit.synthesis.build_synthesis_agent"),
    AgentSite(
        "strategist.ai.agents.compactor.build_compactor_agent",
        "compactor",
        None,
        lambda: [_COMPACTOR_INSTRUCTIONS],
    ),
    AgentSite(
        "strategist.ai.conversation.title_generator.generate_conversation_title",
        "conversation-title",
        None,
        lambda: [_TITLE_INSTRUCTIONS],
    ),
    AgentSite(
        "strategist.ai.single.check_strategy._judge",
        "strategy-judge",
        None,
        lambda: [JUDGE_INSTRUCTIONS],
    ),
    AgentSite(
        "strategist.ai.single.follow_up_generator.generate_follow_up_questions",
        "follow-up-questions",
        None,
        lambda: [_FOLLOW_UP_INSTRUCTIONS],
    ),
    AgentSite(
        "strategist.ai.graph._plan_execute_planner._planner_agent",
        "plan-execute-planner",
        None,
        lambda: [PLANNER_INSTRUCTIONS],
    ),
    AgentSite(
        "strategist.ai.graph._plan_execute_planner._reviewer_agent",
        "plan-execute-reviewer",
        None,
        lambda: [REVIEW_INSTRUCTIONS],
    ),
)


def _qualname(obj: object) -> str | None:
    target = inspect.unwrap(obj) if callable(obj) else obj
    module = inspect.getmodule(target)
    name = getattr(target, "__qualname__", None)
    if module is None or name is None:
        return None
    return f"{module.__name__}.{name.split('.')[0]}"


def _capabilities(agent: Agent[Any, Any]) -> list[AbstractCapability[Any]]:
    leaves: list[AbstractCapability[Any]] = []
    agent.root_capability.apply(leaves.append)
    return leaves


def _wrappers(toolset: AbstractToolset[Any]) -> Iterator[object]:
    yield type(toolset)
    while isinstance(toolset, WrapperToolset):
        toolset = toolset.wrapped
        yield type(toolset)


def _with_closures(obj: object) -> Iterator[object]:
    yield obj
    if inspect.isfunction(obj):
        for inner in inspect.getclosurevars(obj).nonlocals.values():
            if callable(inner):
                yield from _with_closures(inner)


def roots(role: str) -> set[str]:
    agent = BUILT[role]()
    objects: list[object] = []
    for tool in held_tools(agent).values():
        objects.extend([tool.function, tool.prepare, tool.args_validator])
    objects.extend(
        sourced.instruction
        for sourced in agent._instructions
        if not isinstance(sourced.instruction, str)
    )
    objects.extend(validator.function for validator in agent._output_validators)
    objects.extend(type(capability) for capability in _capabilities(agent))
    for toolset in agent.toolsets:
        objects.extend(_wrappers(toolset))
    unwrapped = [inner for each in objects for inner in _with_closures(each)]
    return {name for name in map(_qualname, unwrapped) if name is not None}


def _fences(own: set[str]) -> set[str]:
    return {site.qualname for site in AGENT_SITES} - own


@functools.cache
def reached_units(role: str) -> frozenset[str]:
    own = roots(role)
    return frozenset(reach(own, _fences(own)))


def reached_by(role: str) -> list[Literal]:
    reached = reached_units(role)
    return [literal for literal in all_literals() if literal.enclosing in reached]
