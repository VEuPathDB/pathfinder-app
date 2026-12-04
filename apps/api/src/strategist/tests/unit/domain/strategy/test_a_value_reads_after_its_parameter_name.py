from __future__ import annotations

from veupathdb.domain.parameters import SinglePickValue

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

    assert option_label(criterion, _CODING, "all", noun="gene") == (
        "Protein Coding Only: all"
    )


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
