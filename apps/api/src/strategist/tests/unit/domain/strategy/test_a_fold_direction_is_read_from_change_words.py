from __future__ import annotations

import pytest

from strategist.domain.strategy.constraints import FoldChangeValue, FoldDirection
from strategist.domain.strategy.value_grounding import stated_fold_change


@pytest.mark.parametrize(
    ("words", "direction"),
    [
        ("2-fold increase", "up"),
        ("2-fold increased", "up"),
        ("2-fold upregulation", "up"),
        ("2-fold up-regulated", "up"),
        ("2-fold induced", "up"),
        ("2-fold higher in gametocytes", "up"),
        ("2-fold up", "up"),
        ("2-fold decrease", "down"),
        ("2-fold decreased", "down"),
        ("2-fold reduction", "down"),
        ("2-fold reduced", "down"),
        ("2-fold downregulation", "down"),
        ("2-fold down-regulated", "down"),
        ("2-fold repressed", "down"),
        ("2-fold lower in gametocytes", "down"),
        ("2-fold down", "down"),
    ],
)
def test_a_change_word_states_the_direction(
    words: str, direction: FoldDirection
) -> None:
    assert stated_fold_change(words, "either") == (
        "2-fold",
        FoldChangeValue(cut=2, direction=direction),
    )


@pytest.mark.parametrize(
    "words",
    [
        "at least 2-fold or higher",
        "no lower than 2-fold",
        "2-fold or more",
        "up to 2-fold",
        "at least 2-fold",
    ],
)
def test_a_size_comparison_states_no_direction(words: str) -> None:
    assert stated_fold_change(words, "either") == (
        "2-fold",
        FoldChangeValue(cut=2, direction="either"),
    )
