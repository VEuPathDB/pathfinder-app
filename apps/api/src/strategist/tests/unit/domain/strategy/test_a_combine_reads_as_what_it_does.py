import pytest
from veupathdb.domain.strategy import COMBINE_SEARCH_NAME, CombineOp, StrategyStepNode

from strategist.domain.strategy.combine_naming import (
    combine_display_name,
    given_by_a_researcher,
    step_label,
)
from strategist.domain.strategy.combine_words import combine_words


@pytest.mark.parametrize(
    ("operator", "words"),
    [
        (CombineOp.INTERSECT, "In both"),
        (CombineOp.UNION, "In either"),
        (CombineOp.MINUS, "In the first, not the second"),
        (CombineOp.RMINUS, "In the second, not the first"),
        (CombineOp.LONLY, "The first, ignoring the second"),
        (CombineOp.RONLY, "The second, ignoring the first"),
    ],
)
def test_an_unnamed_combine_reads_as_what_it_does(
    operator: CombineOp, words: str
) -> None:
    unnamed = StrategyStepNode(
        search_name=COMBINE_SEARCH_NAME,
        operator=operator,
        display_name=combine_display_name(operator),
    )

    assert (step_label(unnamed), given_by_a_researcher(words, COMBINE_SEARCH_NAME)) == (
        words,
        False,
    )


def test_a_combine_a_researcher_named_keeps_the_name() -> None:
    named = StrategyStepNode(
        search_name=COMBINE_SEARCH_NAME,
        operator=CombineOp.INTERSECT,
        display_name="Signal peptides without fungal orthologs",
    )

    assert step_label(named) == "Signal peptides without fungal orthologs"


def test_a_colocation_reads_as_near_the_second() -> None:
    assert combine_words(CombineOp.COLOCATE) == "Near the second"
