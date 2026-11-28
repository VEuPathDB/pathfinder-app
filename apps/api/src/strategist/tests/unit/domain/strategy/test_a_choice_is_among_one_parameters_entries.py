from __future__ import annotations

import json
from pathlib import Path

import pytest
from veupathdb.domain.parameters import (
    MultiPickValue,
    ParamValue,
    SinglePickValue,
    VocabOption,
)

from strategist.domain.strategy.operational_spec import (
    BoundValue,
    Criterion,
    OperationalSpec,
)
from strategist.domain.strategy.value_source import (
    choices_judged,
    entries_named,
    stated_source,
    with_choice,
)

_E10 = json.loads(
    (
        Path(__file__).resolve().parents[3]
        / "fixtures"
        / "turns"
        / "e10_domain_database.json"
    ).read_text()
)
_DATABASES = [
    VocabOption.model_validate(v) for v in _E10["domainDatabase"]["vocabulary"]
]
_DATABASE = "domain_database"
_REASON = "The model picked it."


def _held(value: ParamValue, message: str, words: str) -> BoundValue:
    held = BoundValue(value=value, source="default")
    stated = held.sourced(stated_source(words)) if words else held
    return with_choice(stated, _DATABASES, [message], _REASON)


def _judged(*bound: BoundValue) -> list[tuple[str, str]]:
    spec = OperationalSpec(
        criteria=[
            Criterion(id=f"c{k}", text="t", resolved_params={_DATABASE: b})
            for k, b in enumerate(bound)
        ]
    )
    return [
        (held.source, held.basis)
        for c in spec.criteria
        for held in choices_judged(spec, c.id, c.resolved_params).values()
    ]


@pytest.mark.parametrize(
    ("message", "words"),
    [
        ("An InterPro and/or Pfam search.", ""),
        ("An InterPro (or Pfam) search.", ""),
        ("An InterPro, or alternatively Pfam, search.", "Pfam"),
        ("Pfam; InterPro.", "Pfam"),
    ],
)
def test_pfam_bound_where_the_request_also_names_interpro_is_chosen(
    message: str, words: str
) -> None:
    held = _held(SinglePickValue(value="Pfam"), message, words)

    assert _judged(held) == [("chosen", _REASON)]


def test_the_entries_a_request_names_are_read_from_the_vocabulary() -> None:
    assert entries_named(_DATABASES, [_E10["message"]]) == ("INTERPRO", "Pfam")


def test_one_entry_in_a_comma_list_of_prose_is_stated() -> None:
    message = "Genes with a Pfam domain, SignalP peptides, and no TM domain."

    held = _held(SinglePickValue(value="Pfam"), message, "Pfam")

    assert _judged(held) == [("stated", "Pfam")]


def test_every_named_entry_bound_is_stated() -> None:
    message = "An InterPro or Pfam search."
    pfam = _held(SinglePickValue(value="Pfam"), message, "Pfam")
    interpro = _held(SinglePickValue(value="INTERPRO"), message, "InterPro")

    assert _judged(pfam, interpro) == [("stated", "Pfam"), ("stated", "InterPro")]


def test_both_entries_in_one_value_are_stated() -> None:
    message = "An InterPro or Pfam search."
    both = _held(MultiPickValue(values=["Pfam", "INTERPRO"]), message, "Pfam, InterPro")

    assert _judged(both) == [("stated", "Pfam, InterPro")]


def test_an_entry_inside_a_longer_named_entry_is_not_named() -> None:
    organisms = [
        VocabOption(value=name, display=name)
        for name in ("Plasmodium falciparum", "Plasmodium falciparum 3D7", "Babesia")
    ]

    assert entries_named(organisms, ["Plasmodium falciparum 3D7 kinases."]) == (
        "Plasmodium falciparum 3D7",
    )


def test_a_held_choice_is_judged_again_after_a_round_trip() -> None:
    held = _held(SinglePickValue(value="Pfam"), "Pfam; InterPro.", "Pfam")

    read = BoundValue.model_validate(held.model_dump(by_alias=True, mode="json"))

    assert (read.judged({"Pfam", "INTERPRO"}).source, read == held) == ("stated", True)


def test_a_value_sourced_again_keeps_no_choice() -> None:
    held = _held(SinglePickValue(value="Pfam"), "Pfam; InterPro.", "Pfam")

    carded = held.sourced("card", "pfam_option")

    assert (carded.judged(set()).source, carded.choice) == ("card", None)
