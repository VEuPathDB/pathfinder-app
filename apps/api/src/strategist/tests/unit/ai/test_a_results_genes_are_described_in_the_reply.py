from __future__ import annotations

from strategist.ai.single.instructions import SINGLE_INSTRUCTIONS


def test_the_single_agent_answers_what_a_results_genes_do_from_the_site() -> None:
    flat = " ".join(SINGLE_INSTRUCTIONS.split())

    assert (
        "run_enrichment" in flat,
        "read_result_table" in flat,
        "not with a file" in flat,
    ) == (True, True, True)
