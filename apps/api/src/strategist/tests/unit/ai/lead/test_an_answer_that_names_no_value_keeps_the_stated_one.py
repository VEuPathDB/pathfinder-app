"""Words in which a dimension of one value reads no value state no requirement, so
the stated value stays."""

from __future__ import annotations

import pytest

from strategist.ai.lead.answer_requirements import SiteWords, answer_requirement
from strategist.domain.strategy.constraints import ConstraintKind

_SINGLE_VALUED = [
    ConstraintKind.PERCENTILE,
    ConstraintKind.FOLD_CHANGE,
    ConstraintKind.STATISTICAL_THRESHOLD,
    ConstraintKind.DATA_TYPE,
    ConstraintKind.ORGANISM,
    ConstraintKind.RECORD_TYPE,
    ConstraintKind.COMPARATOR,
]
_WORDS = [
    "proceed with defaults",
    "p-value below 1e-5",
    "above the 90th percentile",
    "go with option 2",
    "Plasmodium falciparum 7G8",
]


_READ = {
    ("p-value below 1e-5", ConstraintKind.STATISTICAL_THRESHOLD),
    ("above the 90th percentile", ConstraintKind.PERCENTILE),
}


@pytest.mark.parametrize(
    ("words", "dimension"),
    [
        (words, dimension)
        for words in _WORDS
        for dimension in _SINGLE_VALUED
        if (words, dimension) not in _READ
    ],
)
def test_free_words_state_no_requirement(words: str, dimension: ConstraintKind) -> None:
    stated = answer_requirement(
        "Which value should replace this?", [], words, dimension, SiteWords()
    )

    assert [stated] == [None]


def test_free_words_on_a_dimension_of_many_values_are_a_requirement() -> None:
    stated = answer_requirement(
        "What else should the genes have?",
        [],
        "a GPI anchor",
        ConstraintKind.PROPERTY,
        SiteWords(),
    )

    assert stated is not None
    assert (stated.kind, stated.requested_value) == (
        ConstraintKind.PROPERTY,
        "a GPI anchor",
    )
