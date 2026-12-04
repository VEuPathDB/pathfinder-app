from __future__ import annotations

import pytest
from veupathdb.domain.parameters import SinglePickValue

from strategist.domain.named_value import named_value
from strategist.domain.strategy.operational_spec import BoundValue, Criterion
from strategist.domain.strategy.option_labels import option_label

_CODING = "protein_coding_only"


def _criterion(names: dict[str, str]) -> Criterion:
    return Criterion(
        id="c1",
        text="protein coding genes",
        resolved_params={
            _CODING: BoundValue(value=SinglePickValue(value="yes"), source="default")
        },
        param_display_names=names,
    )


def test_an_option_names_its_value_after_the_parameter_and_a_colon() -> None:
    criterion = _criterion({_CODING: "Protein Coding Only"})

    assert option_label(criterion, _CODING, "all") == ("Protein Coding Only: all")


@pytest.mark.parametrize(
    ("name", "value", "joined"),
    [
        ("Protein Coding Only", "all", "Protein Coding Only: all"),
        ("Exon Count >=", "2", "Exon Count >= 2"),
        ("Exon Count <=", "9", "Exon Count <= 9"),
        ("Floor =", "3", "Floor = 3"),
        ("Score >", "1", "Score > 1"),
        ("Score <", "1", "Score < 1"),
        ("Minor allele frequency >= ", "0.1", "Minor allele frequency >= 0.1"),
        ("SNVs per kb (CDS) <= ", "4", "SNVs per kb (CDS) <= 4"),
    ],
)
def test_a_value_reads_after_its_name_or_after_the_relation_the_name_ends_in(
    name: str, value: str, joined: str
) -> None:
    assert named_value(name, value) == joined


def test_a_stored_display_name_reads_without_its_trailing_colon() -> None:
    criterion = Criterion.model_validate(
        {
            "id": "c1",
            "text": "protein coding genes",
            "resolvedParams": {
                "min": {
                    "value": {"type": "string", "value": "80"},
                    "source": "default",
                    "displayName": "Minimum expression percentile :",
                }
            },
            "paramDisplayNames": {_CODING: "Protein Coding Only:"},
        }
    )

    assert (criterion.display_name_of("min"), criterion.display_name_of(_CODING)) == (
        "Minimum expression percentile",
        "Protein Coding Only",
    )


def test_a_stored_name_of_only_a_colon_falls_back_to_the_parameter() -> None:
    criterion = _criterion({_CODING: ":"})

    assert criterion.display_name_of(_CODING) == _CODING
