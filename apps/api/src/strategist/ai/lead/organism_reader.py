from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from strategist.domain.strategy.constraints import (
    Constraint,
    ConstraintKind,
    OrganismValue,
)
from strategist.domain.strategy.named_taxa import SiteOrganisms
from strategist.domain.strategy.organism_picks import OrganismPick
from strategist.services.strategies.organism_params import site_organism_tree


@dataclass(frozen=True)
class NamedOrganisms:
    constraints: list[Constraint]
    picks: list[OrganismPick]


def _named(c: Constraint, entry: str) -> Constraint:
    return c.model_copy(
        update={"requested_value": entry, "value": OrganismValue(organism=entry)}
    )


async def _with_taxa(site_id: str, site: SiteOrganisms) -> SiteOrganisms:
    tree = await site_organism_tree(site_id)
    return SiteOrganisms(entries=site.entries, taxa=[] if tree is None else tree.taxa)


async def named_organisms(
    site_id: str, constraints: Sequence[Constraint], entries: Sequence[str]
) -> NamedOrganisms:
    site = SiteOrganisms(entries=list(entries))
    read_tree = False
    named: list[Constraint] = []
    picks: list[OrganismPick] = []
    for c in constraints:
        chosen = c.organism
        if c.kind is not ConstraintKind.ORGANISM or chosen is None or not entries:
            named.append(c)
            continue
        if not c.quote:
            named.append(c.model_copy(update={"value": None}))
            continue
        if chosen not in entries and not read_tree:
            site, read_tree = await _with_taxa(site_id, site), True
        organisms = site.under(chosen)
        if len(organisms) == 1:
            named.append(_named(c, organisms[0]))
            continue
        if not organisms:
            named.append(c.model_copy(update={"value": None}))
            continue
        named.append(c.model_copy(update={"requested_value": chosen, "value": None}))
        picks.append(OrganismPick.of(c.quote, organisms))
    return NamedOrganisms(constraints=named, picks=picks)


__all__ = ["NamedOrganisms", "named_organisms"]
