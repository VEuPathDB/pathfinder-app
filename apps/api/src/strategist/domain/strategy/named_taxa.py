"""The taxa of an organism tree, the organisms and taxa a site lists, and the
taxon a requirement states whose organisms a pick takes."""

from __future__ import annotations

from collections.abc import Iterator, Sequence

from pydantic import ConfigDict, Field
from veupathdb.domain.parameters import (
    FAKE_ALL_SENTINEL,
    PhyleticTree,
    WDKTreeBoxVocabNode,
    collect_leaf_terms,
)
from veupathdb.model import CamelModel
from veupathdb.wdk import WDKSearch

from strategist.domain.strategy.constraints import Constraint, ConstraintKind
from strategist.domain.strategy.words import spelled_words

# A taxon groups organisms, so it holds at least two of them.
_FEWEST_ORGANISMS = 2


class NamedTaxon(CamelModel):
    """A taxon a requirement states, by the name the site gives it, and the count
    of organisms under it."""

    model_config = ConfigDict(frozen=True)

    name: str
    organisms: int = Field(ge=_FEWEST_ORGANISMS)

    def label(self) -> str:
        return f"{self.organisms} organisms"


class Taxon(CamelModel):
    """A parent entry of an organism tree or a genus, and the leaf terms under it."""

    model_config = ConfigDict(frozen=True)

    name: str
    leaves: frozenset[str]


class OrganismTree(CamelModel):
    """The taxa of one organism tree, and the leaves under each parent entry's
    term."""

    model_config = ConfigDict(frozen=True)

    taxa: list[Taxon]
    parents: dict[str, frozenset[str]]

    def _leaves(self, terms: Sequence[str]) -> frozenset[str]:
        """The leaves the terms select: a parent entry selects those under it."""
        return frozenset(
            leaf for term in terms for leaf in self.parents.get(term, {term})
        )

    def named(
        self, terms: Sequence[str], requirements: Sequence[Constraint]
    ) -> tuple[NamedTaxon, str] | None:
        """The taxon whose organisms the terms select, when an organism
        requirement states it, and the requirement's words."""
        leaves = self._leaves(terms)
        if len(leaves) < _FEWEST_ORGANISMS:
            return None
        fitting = {t.name for t in self.taxa if t.leaves == leaves}
        for c in requirements:
            name = c.organism or c.requested_value
            if c.kind is ConstraintKind.ORGANISM and c.quote and name in fitting:
                return NamedTaxon(name=name, organisms=len(leaves)), c.quote
        return None


class SiteOrganisms(CamelModel):
    model_config = ConfigDict(frozen=True)

    entries: list[str] = Field(default_factory=list)
    taxa: list[Taxon] = Field(default_factory=list)

    def listed(self) -> list[str]:
        grouped = [t.name for t in self.taxa if len(t.leaves) >= _FEWEST_ORGANISMS]
        return list(dict.fromkeys([*self.entries, *grouped]))

    def under(self, name: str) -> list[str]:
        if name in self.entries:
            return [name]
        leaves = next((t.leaves for t in self.taxa if t.name == name), frozenset())
        return [entry for entry in self.entries if entry in leaves]


def _nodes(node: WDKTreeBoxVocabNode) -> Iterator[WDKTreeBoxVocabNode]:
    """Every entry under the node, the synthetic root left out."""
    if node.data.term != FAKE_ALL_SENTINEL:
        yield node
    for child in node.children:
        yield from _nodes(child)


def _label(node: WDKTreeBoxVocabNode) -> str:
    return node.data.display or node.data.term


def _genera(leaves: Sequence[tuple[str, str]]) -> list[Taxon]:
    """Each genus the leaf labels begin with, and the leaves whose label does."""
    named: dict[str, str] = {}
    under: dict[str, set[str]] = {}
    for label, term in leaves:
        head = spelled_words(label)[:1]
        if head:
            key = head[0].casefold()
            named.setdefault(key, head[0])
            under.setdefault(key, set()).add(term)
    return [
        Taxon(name=named[key], leaves=frozenset(terms)) for key, terms in under.items()
    ]


def _organism_tree(root: WDKTreeBoxVocabNode) -> OrganismTree:
    """The taxa of the tree: each parent entry, then each genus of its leaves."""
    nodes = list(_nodes(root))
    parents = {
        n.data.term: frozenset(collect_leaf_terms(n)) for n in nodes if n.children
    }
    return OrganismTree(
        taxa=[
            *(
                Taxon(name=_label(n), leaves=parents[n.data.term])
                for n in nodes
                if n.children
            ),
            *_genera([(_label(n), n.data.term) for n in nodes if not n.children]),
        ],
        parents=parents,
    )


def organism_trees(definition: WDKSearch) -> dict[str, OrganismTree]:
    """The organism tree of each organism parameter the search draws as a tree."""
    trees: dict[str, OrganismTree] = {}
    for param in definition.parameters or []:
        match param.vocabulary:
            case WDKTreeBoxVocabNode() as root if param.is_organism:
                trees[param.name] = _organism_tree(root)
            case _:
                pass
    return trees


def phyletic_organism_tree(tree: PhyleticTree) -> OrganismTree:
    """The taxa of a phyletic tree: each clade, then each genus of its genomes."""
    nodes = list(tree.nodes())
    parents = {
        n.code: frozenset(tree.genomes_under([n.code])) for n in nodes if n.clade
    }
    return OrganismTree(
        taxa=[
            *(Taxon(name=n.label, leaves=parents[n.code]) for n in nodes if n.clade),
            *_genera([(n.label, n.code) for n in nodes if not n.clade]),
        ],
        parents=parents,
    )


__all__ = [
    "NamedTaxon",
    "OrganismTree",
    "SiteOrganisms",
    "organism_trees",
    "phyletic_organism_tree",
]
