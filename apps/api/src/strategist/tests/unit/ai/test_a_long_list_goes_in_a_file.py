from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from pydantic_ai import Agent

from strategist.ai.explore._explore_instructions import EXPLORE_INSTRUCTIONS
from strategist.ai.explore.explore_agent import build_explore_agent
from strategist.ai.single.agent import build_single_agent
from strategist.ai.single.instructions import SINGLE_INSTRUCTIONS
from strategist.tests._support.agent_texts import held_tools


def _flat(text: str) -> str:
    return " ".join(text.split())


def test_both_agents_keep_a_long_list_out_of_the_reply() -> None:
    sentence = (
        "A list longer than a few records stays out of the reply: give its count."
    )
    assert (
        sentence in _flat(SINGLE_INSTRUCTIONS),
        sentence in _flat(EXPLORE_INSTRUCTIONS),
    ) == (True, True)


def test_no_instruction_sends_a_long_list_to_a_file() -> None:
    sentence = "goes in a file from"
    assert (
        sentence in SINGLE_INSTRUCTIONS,
        sentence in EXPLORE_INSTRUCTIONS,
    ) == (False, False)


@pytest.mark.parametrize("build", [build_single_agent, build_explore_agent])
def test_a_file_is_made_only_when_the_researcher_asks_for_one(
    build: Callable[[], Agent[Any, Any]],
) -> None:
    description = _flat(held_tools(build())["export_result"].description or "")

    assert "Call it only when the researcher asks for a file." in description
