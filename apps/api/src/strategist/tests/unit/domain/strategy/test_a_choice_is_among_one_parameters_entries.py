from __future__ import annotations

import json
from collections.abc import Sequence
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
from strategist.domain.strategy.stated_source import SpecWords
from strategist.domain.strategy.value_choice import (
    choices_judged,
    entries_named,
    with_choice,
)
from strategist.domain.strategy.value_source import stated_source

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


def _held(
    value: ParamValue, message: str, words: str, offered: Sequence[str] = ()
) -> BoundValue:
    held = BoundValue(value=value, source="default")
    stated = held.sourced(stated_source(words)) if words else held
    return with_choice(stated, _DATABASES, [message], offered, _REASON)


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
    ("message", "offered", "words"),
    [
        ("An InterPro (or Pfam) search.", "An InterPro (or Pfam) search", ""),
        ("Pfam or InterPro, whichever.", "Pfam or InterPro, whichever", "Pfam"),
        (_E10["message"], "an InterPro or Pfam search", ""),
    ],
)
def test_pfam_bound_among_the_alternatives_the_reader_read_is_chosen(
    message: str, offered: str, words: str
) -> None:
    held = _held(SinglePickValue(value="Pfam"), message, words, [offered])

    assert _judged(held) == [("chosen", _REASON)]


def test_entries_named_with_no_alternative_read_are_stated() -> None:
    held = _held(SinglePickValue(value="Pfam"), "Pfam; InterPro.", "Pfam")

    assert _judged(held) == [("stated", "Pfam")]


def test_the_entries_a_request_names_are_read_from_the_vocabulary() -> None:
    assert [e.value for e in entries_named(_DATABASES, [_E10["message"]])] == [
        "INTERPRO",
        "Pfam",
    ]


def test_one_entry_in_a_comma_list_of_prose_is_stated() -> None:
    message = "Genes with a Pfam domain, SignalP peptides, and no TM domain."

    held = _held(SinglePickValue(value="Pfam"), message, "Pfam")

    assert _judged(held) == [("stated", "Pfam")]


def test_every_named_entry_bound_is_stated() -> None:
    message = "An InterPro or Pfam search."
    pfam = _held(SinglePickValue(value="Pfam"), message, "Pfam", [message])
    interpro = _held(SinglePickValue(value="INTERPRO"), message, "InterPro", [message])

    assert _judged(pfam, interpro) == [("stated", "Pfam"), ("stated", "InterPro")]


def test_both_entries_in_one_value_are_stated() -> None:
    message = "An InterPro or Pfam search."
    both = _held(
        MultiPickValue(values=["Pfam", "INTERPRO"]),
        message,
        "Pfam, InterPro",
        [message],
    )

    assert _judged(both) == [("stated", "Pfam, InterPro")]


def test_an_entry_inside_a_longer_named_entry_is_not_named() -> None:
    organisms = [
        VocabOption(value=name, display=name)
        for name in ("Plasmodium falciparum", "Plasmodium falciparum 3D7", "Babesia")
    ]

    assert [
        e.value
        for e in entries_named(organisms, ["Plasmodium falciparum 3D7 kinases."])
    ] == ["Plasmodium falciparum 3D7"]


_ME49 = "Toxoplasma gondii ME49"
_GT1 = "Toxoplasma gondii GT1"
_STRAINS = [VocabOption(value=name, display=name) for name in (_ME49, _GT1)]
_FIRST = f"Kinases in {_ME49}."
_SWITCH = f"Switch it to {_GT1}."


def _organism_judged(
    held: BoundValue, request_texts: list[str], offered: Sequence[str] = ()
) -> tuple[str, str]:
    chosen = with_choice(held, _STRAINS, request_texts, offered, _REASON)
    spec = OperationalSpec(
        criteria=[Criterion(id="c_org", text="t", resolved_params={"o": chosen})]
    )
    [judged] = choices_judged(spec, "c_org", {"o": chosen}).values()
    return judged.source, judged.basis


def test_a_strain_an_edit_switches_to_is_stated() -> None:
    held = BoundValue(value=SinglePickValue(value=_GT1), source="default").sourced(
        stated_source(_GT1)
    )

    assert _organism_judged(held, [_FIRST, _SWITCH]) == ("stated", _GT1)


def test_a_strain_an_edit_switches_from_and_to_is_stated() -> None:
    held = BoundValue(value=SinglePickValue(value=_GT1), source="default").sourced(
        stated_source(_GT1)
    )

    assert _organism_judged(held, [_FIRST, f"Switch it from {_ME49} to {_GT1}."]) == (
        "stated",
        _GT1,
    )


def test_a_default_value_reads_only_the_latest_message() -> None:
    held = BoundValue(value=SinglePickValue(value=_ME49), source="default")
    offered = f"{_GT1} or {_ME49}"

    assert _organism_judged(held, [f"{offered}?", _SWITCH], [offered]) == (
        "default",
        "",
    )


def test_an_organism_named_only_as_context_leaves_the_stated_one_stated() -> None:
    pf3d7, berghei = "Plasmodium falciparum 3D7", "Plasmodium berghei ANKA"
    organisms = [VocabOption(value=name, display=name) for name in (pf3d7, berghei)]
    message = f"Kinases in {pf3d7}, like the ones known in {berghei}."
    held = BoundValue(value=SinglePickValue(value=pf3d7), source="default").sourced(
        stated_source(pf3d7)
    )
    chosen = with_choice(held, organisms, [message], [], _REASON)
    spec = OperationalSpec(
        criteria=[Criterion(id="c_org", text="t", resolved_params={"o": chosen})]
    )

    [judged] = choices_judged(spec, "c_org", {"o": chosen}).values()

    assert (judged.source, judged.basis) == ("stated", pf3d7)


def test_a_held_choice_is_judged_again_after_a_round_trip() -> None:
    held = _held(
        SinglePickValue(value="Pfam"), "Pfam; InterPro.", "Pfam", ["Pfam; InterPro"]
    )

    read = BoundValue.model_validate(held.model_dump(by_alias=True, mode="json"))

    bound = SpecWords(terms=frozenset({"Pfam", "INTERPRO"}), stated=())

    assert (read.judged(bound).source, read == held) == ("stated", True)


def test_a_value_sourced_again_keeps_no_choice() -> None:
    held = _held(
        SinglePickValue(value="Pfam"), "Pfam; InterPro.", "Pfam", ["Pfam; InterPro"]
    )

    carded = held.sourced("card", "pfam_option")

    nothing = SpecWords(terms=frozenset(), stated=())

    assert (carded.judged(nothing).source, carded.choice) == ("card", None)


def test_an_entry_named_inside_another_stated_value_is_no_alternative() -> None:
    species = [
        VocabOption(value="pfal", display="Plasmodium falciparum"),
        VocabOption(value="hsap", display="Homo sapiens"),
    ]
    message = "Plasmodium falciparum 3D7 genes with no ortholog in Homo sapiens."
    excluded = with_choice(
        BoundValue(value=MultiPickValue(values=["hsap"]), source="default").sourced(
            stated_source("Homo sapiens")
        ),
        species,
        [message],
        [message],
        _REASON,
    )
    organism = BoundValue(
        value=SinglePickValue(value="Plasmodium falciparum 3D7"), source="default"
    ).sourced(stated_source("Plasmodium falciparum 3D7"))
    spec = OperationalSpec(
        criteria=[
            Criterion(id="c_org", text="t", resolved_params={"organism": organism}),
            Criterion(
                id="c_profile", text="t", resolved_params={"excluded_species": excluded}
            ),
        ]
    )

    judged = choices_judged(spec, "c_profile", {"excluded_species": excluded})

    assert (judged["excluded_species"].source, judged["excluded_species"].basis) == (
        "stated",
        "Homo sapiens",
    )
