from __future__ import annotations

from typing import Any

from pydantic_ai.toolsets.abstract import AbstractToolset
from pydantic_ai.toolsets.function import FunctionToolset
from pydantic_ai.toolsets.wrapper import WrapperToolset

from strategist.ai.tools.toolsets import eda
from strategist.tests._support.tool_names import named_tools


def _function_toolset(toolset: AbstractToolset[Any]) -> FunctionToolset[Any]:
    while isinstance(toolset, WrapperToolset):
        toolset = toolset.wrapped
    assert isinstance(toolset, FunctionToolset)
    return toolset


def test_every_eda_description_names_only_tools_the_eda_toolset_holds() -> None:
    tools = _function_toolset(eda.build_toolset()).tools
    held = frozenset(tools)

    foreign = {
        name: sorted(named_tools(tool.tool_def.description or "") - held)
        for name, tool in tools.items()
    }

    assert {name: names for name, names in foreign.items() if names} == {}
