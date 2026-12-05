from __future__ import annotations

from strategist.ai.single.instructions import SINGLE_INSTRUCTIONS


def _flat(text: str) -> str:
    return " ".join(text.split())


def test_the_ortholog_transform_is_stated_as_what_it_returns() -> None:
    text = _flat(SINGLE_INSTRUCTIONS)

    assert "transform back" not in text
    assert (
        "returns the genes of the organisms it is set to that are orthologs, or "
        "paralogs, of its input genes"
    ) in text


def test_the_count_compare_rule_lists_no_examples() -> None:
    text = _flat(SINGLE_INSTRUCTIONS)

    assert (
        "A question that compares counts is counted with count_search and changes no "
        "step."
    ) in text
    assert "two strains" not in text
