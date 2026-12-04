"""An unquoted several-word text matches any of its words, so it is counted
again with each operand quoted as a phrase, whoever wrote it."""

from __future__ import annotations

from veupathdb.domain.parameters import StringValue

from strategist.domain.caveats import PhraseCaveat, phrase_caveats
from strategist.domain.strategy.operational_spec import (
    Criterion,
    Measurement,
    OperationalSpec,
)
from strategist.tests._support.bound_values import bound

# VectorBase GenesByText over product in Anopheles gambiae PEST, read live:
# the unquoted words count 158 genes, the quoted phrase 114.
_WORDS, _PHRASE = 158, 114


def test_the_two_counts_are_a_caveat() -> None:
    spec = OperationalSpec(
        goal="P450 genes",
        criteria=[
            Criterion(
                id="c_p450",
                text="cytochrome P450 family members",
                search_name="GenesByText",
                resolved_params=bound(
                    {"text_expression": StringValue(value="cytochrome P450")}
                ),
                param_display_names={"text_expression": "Text term"},
                measurements=[
                    Measurement(
                        kind="phrase_reading",
                        param="text_expression",
                        count=_PHRASE,
                        reading='"cytochrome P450"',
                    )
                ],
                result_count=_WORDS,
            )
        ],
    )

    [caveat] = phrase_caveats(spec)

    assert caveat == PhraseCaveat(
        criterion_id="c_p450",
        param_display_name="Text term",
        value="cytochrome P450",
        words_count=_WORDS,
        phrase_count=_PHRASE,
    )
    assert caveat.sentence == (
        "Text term 'cytochrome P450' is unquoted, so the site matches any of its "
        "words: 158 genes; as the phrase: 114 genes"
    )


# GiardiaDB GenesByText over product and Products in Giardia Assemblage A
# isolate WB, read live: the unquoted words, and each operand as a phrase.
_VSP_WORDS, _VSP_PHRASES = 7131, 261
