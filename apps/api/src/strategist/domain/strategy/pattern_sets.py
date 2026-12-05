from __future__ import annotations

from collections.abc import Iterator
from fractions import Fraction
from math import ceil, floor

from pydantic import ConfigDict
from veupathdb.domain.parameters import PhyleticTree
from veupathdb.model import CamelModel
from veupathdb_mcp.catalog import (
    AllExcept,
    AllOf,
    AnyOf,
    CodeSet,
    CompareTerm,
    CountTerm,
    EachGenomeOf,
    EachSpeciesOf,
    NoneOf,
    PhyleticPattern,
)

type NamedSet = CodeSet | AllExcept | EachSpeciesOf | EachGenomeOf

_WORDS = {
    "at_least": "at least",
    "more_than": "more than",
    "exactly": "exactly",
}


class SetSize(CamelModel):
    model_config = ConfigDict(frozen=True)

    kind: str
    codes: tuple[str, ...]
    excluding: tuple[str, ...] = ()
    genomes: int


class CountBeyondSet(CamelModel):
    model_config = ConfigDict(frozen=True)

    condition: str
    value: float
    named: str
    genomes: int

    @property
    def sentence(self) -> str:
        return (
            f"{_WORDS[self.condition]} {self.value:g} genomes of {self.named} asks for "
            f"more genomes than it holds: its codes cover {self.genomes} genomes on "
            "the site's taxonomy. Read each set's genome count from `sets`, or state "
            "the bound as a share."
        )


def _largest_part(named: NamedSet, tree: PhyleticTree) -> int:
    return max((len(part) for part in named.parts(tree)), default=0)


def _excluding(named: NamedSet) -> tuple[str, ...]:
    match named:
        case AllExcept():
            return ()
        case CodeSet() | EachSpeciesOf() | EachGenomeOf():
            return tuple(named.excluding)


def terms_of(pattern: PhyleticPattern) -> Iterator[CountTerm | CompareTerm]:
    match pattern:
        case AllOf() | AnyOf() | NoneOf():
            for term in pattern.terms:
                yield from terms_of(term)
        case CountTerm() | CompareTerm():
            yield pattern


def _sets_of(term: CountTerm | CompareTerm) -> list[NamedSet]:
    match term:
        case CountTerm():
            return [term.of]
        case CompareTerm():
            return [term.left, term.right]


def set_sizes(pattern: PhyleticPattern, tree: PhyleticTree) -> tuple[SetSize, ...]:
    named = [named for term in terms_of(pattern) for named in _sets_of(term)]
    sizes = (
        SetSize(
            kind=one.kind,
            codes=tuple(one.codes),
            excluding=_excluding(one),
            genomes=len(one.genomes(tree)),
        )
        for one in named
    )
    return tuple(dict.fromkeys(sizes))


def count_terms(pattern: PhyleticPattern) -> Iterator[CountTerm]:
    for term in terms_of(pattern):
        match term:
            case CountTerm():
                yield term
            case CompareTerm():
                continue


def _beyond(term: CountTerm, tree: PhyleticTree) -> CountBeyondSet | None:
    if term.measure != "genomes" or term.value is None:
        return None
    if term.condition not in _WORDS:
        return None
    largest = _largest_part(term.of, tree)
    value = Fraction(str(term.value))
    least = floor(value) + 1 if term.condition == "more_than" else ceil(value)
    held = least > largest
    if not held:
        return None
    return CountBeyondSet(
        condition=term.condition,
        value=term.value,
        named=term.of.outline(),
        genomes=largest,
    )


def counts_beyond_their_sets(
    pattern: PhyleticPattern, tree: PhyleticTree
) -> list[CountBeyondSet]:
    return [
        beyond
        for term in count_terms(pattern)
        if (beyond := _beyond(term, tree)) is not None
    ]


__all__ = [
    "CountBeyondSet",
    "SetSize",
    "count_terms",
    "counts_beyond_their_sets",
    "set_sizes",
    "terms_of",
]
