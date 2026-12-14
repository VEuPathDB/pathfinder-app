"""The tools an agent's instructions rely on are the tools its toolsets register."""

from __future__ import annotations

import importlib

import pytest

from strategist.tests._support.agent_texts import BUILT
from strategist.tests._support.sub_agents import agent_tool_names
from strategist.tests._support.tool_names import served_tool_names


def _all_registered_names() -> set[str]:
    return {name for build in BUILT.values() for name in agent_tool_names(build())}


def test_the_research_reads_are_served_and_not_registered() -> None:
    """The research tools reach an agent through the source, not a toolset."""
    assert {
        "research_literature_search",
        "research_read_paper",
        "research_web_search",
    } == served_tool_names()
    assert served_tool_names() & _all_registered_names() == set()


def test_update_search_decision_absent() -> None:
    """The superseded discovery-decision tool no longer exists."""
    with pytest.raises(ModuleNotFoundError):
        importlib.import_module("strategist.ai.tools.standalone.catalog_selection")
