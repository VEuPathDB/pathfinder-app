from __future__ import annotations

import functools
import re
from typing import Any

from pydantic_ai import Agent
from pydantic_ai.toolsets import DynamicToolset, FunctionToolset, WrapperToolset

from strategist.ai.audit import auditor
from strategist.ai.graph import runtime
from strategist.ai.single import shared_toolsets
from strategist.ai.single.agent import build_single_agent
from strategist.platform.tool_sources import RESEARCH_TOOL_SOURCE
from strategist.tests._support.sub_agents import agent_tool_names

_TURN_SOURCES: tuple[object, ...] = (
    shared_toolsets.turn_tool_sources,
    runtime.turn_tool_sources,
    auditor.turn_tool_sources,
)


RETIRED_TOOLS: frozenset[str] = frozenset(
    {
        "create_leaf_step",
        "combine_steps",
        "update_step",
        "search_eda_studies",
        "describe_eda_study",
        "open_eda_analysis",
        "set_eda_filters",
        "preview_eda_subset",
        "run_eda_compute",
        "run_eda_dimensionality_reduction",
        "read_eda_statistics",
        "create_eda_step",
        "ask_eda_cut",
    }
)


def served_tool_names() -> set[str]:
    return {
        f"{RESEARCH_TOOL_SOURCE.name}_{tool}"
        for tool in RESEARCH_TOOL_SOURCE.tools or ()
    }


def _serves_research(agent: Agent[Any, Any]) -> bool:
    return any(
        isinstance(toolset, DynamicToolset) and toolset.toolset_func in _TURN_SOURCES
        for toolset in agent.toolsets
    )


def held_tool_names(agent: Agent[Any, Any]) -> frozenset[str]:
    served = served_tool_names() if _serves_research(agent) else set()
    return frozenset(agent_tool_names(agent) | served)


def _agents() -> list[Agent[Any, Any]]:
    return [build_single_agent(), auditor.build_auditor_agent()]


@functools.cache
def all_tool_names() -> frozenset[str]:
    held = {name for agent in _agents() for name in held_tool_names(agent)}
    return frozenset(held | served_tool_names())


def _own_parameters(agent: Agent[Any, Any]) -> dict[str, frozenset[str]]:
    held: dict[str, frozenset[str]] = {}
    for held_toolset in agent.toolsets:
        toolset = held_toolset
        while isinstance(toolset, WrapperToolset):
            toolset = toolset.wrapped
        if isinstance(toolset, FunctionToolset):
            for name, tool in toolset.tools.items():
                schema = tool.tool_def.parameters_json_schema
                held[name] = frozenset(schema.get("properties", {}))
    return held


@functools.cache
def tool_parameters() -> dict[str, frozenset[str]]:
    return {
        name: own for agent in _agents() for name, own in _own_parameters(agent).items()
    }


def _mention(name: str) -> re.Pattern[str]:
    if "_" in name:
        return re.compile(rf"(?<![\w.\-/]){re.escape(name)}(?![\w=]|:\S)")
    return re.compile(rf"`{re.escape(name)}`|(?<![\w.\-/]){re.escape(name)}\(")


@functools.cache
def _mentions() -> tuple[tuple[str, re.Pattern[str]], ...]:
    vocabulary = all_tool_names() | RETIRED_TOOLS
    return tuple((name, _mention(name)) for name in sorted(vocabulary))


def named_tools(text: str) -> frozenset[str]:
    return frozenset(name for name, found in _mentions() if found.search(text))


def foreign_names(text: str, agent: Agent[Any, Any]) -> list[str]:
    return sorted(named_tools(text) - held_tool_names(agent))
