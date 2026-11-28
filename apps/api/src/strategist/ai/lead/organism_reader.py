from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from veupathdb.domain.parameters import VocabOption, exact_entry

from strategist.domain.strategy.constraints import (
    Constraint,
    ConstraintKind,
    OrganismValue,
    OrthologValue,
)
from strategist.domain.strategy.named_taxa import OrganismTree
from strategist.domain.strategy.organism_phrases import (
    completed_entry,
    entries_holding,
    entry_holding,
)
from strategist.domain.strategy.organism_picks import OrganismPick
from strategist.services.strategies.organism_params import site_organism_tree


@dataclass(frozen=True)
class NamedOrganisms:
    constraints: list[Constraint]
    picks: list[OrganismPick]


def _orthologs_named(
    c: Constraint, message: str, vocabulary: Sequence[str], options: list[VocabOption]
) -> Constraint:
    match c.value:
        case OrthologValue(organisms=organisms) as asked:
            entries = [_entry(o, message, vocabulary, options) or o for o in organisms]
            named = asked.model_copy(update={"organisms": entries})
            return c.model_copy(update={"value": named})
        case _:
            return c


def _named(c: Constraint, entry: str) -> Constraint:
    return c.model_copy(
        update={"requested_value": entry, "value": OrganismValue(organism=entry)}
    )


def _entry(
    words: str, message: str, vocabulary: Sequence[str], options: list[VocabOption]
) -> str | None:
    exact = exact_entry(options, words)
    return (
        completed_entry(words, message, vocabulary)
        or (None if exact is None else exact.value)
        or entry_holding(words, message, vocabulary)
    )


def site_entry(words: str, vocabulary: Sequence[str]) -> str | None:
    """The one organism of the site the words name, or None when they name none or several."""
    options = [VocabOption(value=entry, display=entry) for entry in vocabulary]
    return _entry(words, words, vocabulary, options)


def _organisms_named(
    words: str, message: str, vocabulary: Sequence[str], tree: OrganismTree | None
) -> list[str]:
    taxa = [] if tree is None else tree.taxa
    names = [t.name for t in taxa]
    options = [VocabOption(value=name, display=name) for name in names]
    taxon = _entry(words, message, names, options)
    if taxon is None:
        return entries_holding(words, message, vocabulary)
    under = next(t.leaves for t in taxa if t.name == taxon)
    return [entry for entry in vocabulary if entry in under]


async def named_organisms(
    site_id: str,
    constraints: Sequence[Constraint],
    message: str,
    vocabulary: Sequence[str],
) -> NamedOrganisms:
    options = [VocabOption(value=entry, display=entry) for entry in vocabulary]
    named: list[Constraint] = []
    picks: list[OrganismPick] = []
    tree: OrganismTree | None = None
    read_tree = False
    for c in constraints:
        if c.kind is ConstraintKind.ORTHOLOG:
            named.append(_orthologs_named(c, message, vocabulary, options))
            continue
        words = c.organism
        if c.kind is not ConstraintKind.ORGANISM or words is None or not vocabulary:
            named.append(c)
            continue
        if not c.quote:
            named.append(c.model_copy(update={"value": None}))
            continue
        entry = _entry(words, message, vocabulary, options)
        if entry is not None:
            named.append(_named(c, entry))
            continue
        if not read_tree:
            tree, read_tree = await site_organism_tree(site_id), True
        organisms = _organisms_named(words, message, vocabulary, tree)
        if len(organisms) == 1:
            named.append(_named(c, organisms[0]))
            continue
        named.append(c.model_copy(update={"value": None}))
        if organisms:
            picks.append(OrganismPick.of(c.quote, organisms))
    return NamedOrganisms(constraints=named, picks=picks)


__all__ = ["NamedOrganisms", "named_organisms", "site_entry"]
