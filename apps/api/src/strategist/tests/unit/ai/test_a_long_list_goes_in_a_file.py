from __future__ import annotations

from strategist.ai.explore._explore_instructions import EXPLORE_INSTRUCTIONS
from strategist.ai.single.instructions import SINGLE_INSTRUCTIONS


def test_both_agents_put_a_long_list_in_a_file() -> None:
    sentence = "A list longer than a few records goes in a file from"
    assert (sentence in SINGLE_INSTRUCTIONS, sentence in EXPLORE_INSTRUCTIONS) == (
        True,
        True,
    )
