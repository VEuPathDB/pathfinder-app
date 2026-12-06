from __future__ import annotations

import pytest

from strategist.ai.explore._explore_instructions import EXPLORE_INSTRUCTIONS
from strategist.ai.single.instructions import SINGLE_INSTRUCTIONS


@pytest.mark.parametrize(
    "instructions",
    [SINGLE_INSTRUCTIONS, EXPLORE_INSTRUCTIONS],
    ids=["single", "explore"],
)
def test_each_agent_answers_what_a_results_genes_do_from_the_site(
    instructions: str,
) -> None:
    flat = " ".join(instructions.split())

    assert (
        "run_enrichment" in flat,
        "read_result_table" in flat,
        "not with a file" in flat,
    ) == (True, True, True)
