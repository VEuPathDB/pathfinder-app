from __future__ import annotations

from strategist.ai.single.agent import build_single_agent
from strategist.ai.single.instructions import SINGLE_INSTRUCTIONS
from strategist.tests._support.agent_texts import held_tools


def _flat(text: str) -> str:
    return " ".join(text.split())


def test_the_single_agent_keeps_a_long_list_out_of_the_reply() -> None:
    sentence = (
        "A list longer than a few records stays out of the reply: give its count."
    )
    assert _flat(SINGLE_INSTRUCTIONS).count(sentence) == 1


def test_no_instruction_sends_a_long_list_to_a_file() -> None:
    assert "goes in a file from" not in SINGLE_INSTRUCTIONS


def test_a_file_is_made_only_when_the_researcher_asks_for_one() -> None:
    description = _flat(
        held_tools(build_single_agent())["export_result"].description or ""
    )

    assert "Call it only when the researcher asks for a file." in description
