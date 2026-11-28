"""A pick of more than one organism is named by a taxon a requirement states
whose organisms are the pick's: a parent entry of the tree, or the genus its
leaf labels begin with."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from strategist.domain.strategy.constraints import (
    Constraint,
    ConstraintKind,
    ConstraintSource,
    OrganismValue,
)
from strategist.domain.strategy.named_taxa import (
    NamedTaxon,
    SiteOrganisms,
    organism_trees,
)
from strategist.tests._support.recorded_searches import suite_search

# The piroplasmadb organism tree holds Babesia under the family Babesiidae and
# under no genus entry, and Theileria under a genus entry of its own.
_TREE = organism_trees(suite_search("search_genes_by_taxon_piroplasmadb"))["organism"]
BABESIA_LEAVES = [
    "Babesia bigemina strain BOND",
    "Babesia bovis T2Bo",
    "Babesia caballi USDA-D6B2",
    "Babesia divergens strain 1802A",
    "Babesia duncani strain WA1 2023",
    "Babesia gibsoni Azabu",
    "Babesia microti strain RI",
    "Babesia ovata strain Miyake",
    "Babesia ovis Selcuk",
    "Babesia sp. Xinjiang Xinjiang",
]
_BABESIA_SPECIES = [
    "Babesia bigemina",
    "Babesia bovis",
    "Babesia caballi",
    "Babesia divergens",
    "Babesia duncani",
    "Babesia gibsoni",
    "Babesia microti",
    "Babesia ovata",
    "Babesia ovis",
    "Babesia sp. Xinjiang",
]
_THEILERIA = [
    "Theileria annulata strain Ankara",
    "Theileria equi strain WA",
    "Theileria orientalis Fish Creek",
    "Theileria orientalis Goon Nure",
    "Theileria orientalis strain Shintoku",
    "Theileria parva strain Muguga",
]
_GENUS = (NamedTaxon(name="Babesia", organisms=10), "Babesia")


def _stated(name: str, quote: str = "", *, entry: bool = False) -> Constraint:
    return Constraint(
        kind=ConstraintKind.ORGANISM,
        requested_value=name,
        label="organism",
        source=ConstraintSource.USER_EXPLICIT,
        quote=quote or name,
        value=OrganismValue(organism=name) if entry else None,
    )


ACROSS_BABESIA = "Genes across Babesia with the GO term 'protein glycosylation'"
BABESIA_STATED = [_stated("Babesia")]


def test_a_genus_a_requirement_states_takes_every_leaf_its_labels_begin_with() -> None:
    assert _TREE.named(BABESIA_LEAVES, BABESIA_STATED) == _GENUS


def test_the_species_entries_beside_their_leaves_take_the_same_organisms() -> None:
    assert _TREE.named([*_BABESIA_SPECIES, *BABESIA_LEAVES], BABESIA_STATED) == _GENUS


def test_a_parent_entry_takes_the_leaves_under_it() -> None:
    assert _TREE.named(["Babesiidae"], BABESIA_STATED) == _GENUS


def test_the_taxon_is_shown_by_the_requirement_s_words() -> None:
    assert _TREE.named(_THEILERIA, [_stated("Theileria", "theileria")]) == (
        NamedTaxon(name="Theileria", organisms=6),
        "theileria",
    )


def test_a_taxon_the_reader_typed_names_it() -> None:
    assert _TREE.named(_THEILERIA, [_stated("Theileria", entry=True)]) == (
        NamedTaxon(name="Theileria", organisms=6),
        "Theileria",
    )


def test_two_species_entries_name_no_taxon() -> None:
    stated = [
        _stated("Babesia bovis T2Bo", entry=True),
        _stated("Babesia microti strain RI", entry=True),
    ]

    assert [_TREE.named(BABESIA_LEAVES, stated)] == [None]


def test_a_pick_of_part_of_the_genus_names_no_taxon() -> None:
    picks = (BABESIA_LEAVES[:9], BABESIA_LEAVES)

    assert [_TREE.named(p, BABESIA_STATED) for p in picks] == [None, _GENUS]


def test_a_genus_of_one_organism_names_no_taxon() -> None:
    stated = [_stated("Cytauxzoon"), _stated("Theileria")]
    picks = (["Cytauxzoon felis strain Winnie"], _THEILERIA)

    assert [_TREE.named(p, stated) for p in picks] == [
        None,
        (NamedTaxon(name="Theileria", organisms=6), "Theileria"),
    ]


def test_the_taxon_shows_its_organism_count() -> None:
    assert NamedTaxon(name="Babesia", organisms=10).label() == "10 organisms"


def test_a_taxon_of_one_organism_is_refused() -> None:
    with pytest.raises(ValidationError, match="greater than or equal to 2"):
        NamedTaxon(name="Cytauxzoon", organisms=1)


_SITE = SiteOrganisms(entries=[*BABESIA_LEAVES, *_THEILERIA], taxa=_TREE.taxa)


def test_the_site_lists_its_entries_then_each_taxon_of_two_or_more() -> None:
    assert _SITE.listed() == [
        *BABESIA_LEAVES,
        *_THEILERIA,
        "Babesiidae",
        "Theileriidae",
        "Theileria",
        "Theileria orientalis",
        "Babesia",
    ]


def test_an_entry_names_itself_and_a_taxon_the_entries_under_it() -> None:
    assert [
        _SITE.under("Babesia bovis T2Bo"),
        _SITE.under("Theileria orientalis"),
        _SITE.under("Babesia bovis"),
        _SITE.under("Plasmodium"),
    ] == [["Babesia bovis T2Bo"], _THEILERIA[2:5], ["Babesia bovis T2Bo"], []]
