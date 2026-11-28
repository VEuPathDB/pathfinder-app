"""Who set a bound value: the request, a card, the site default or the model."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal

from veupathdb.domain.parameters import ParamValue

from strategist.domain.strategy.constraint_grounding import grounded
from strategist.domain.strategy.constraints import (
    Constraint,
    ConstraintKind,
    ConstraintStatus,
)
from strategist.domain.strategy.named_taxa import NamedTaxon
from strategist.domain.strategy.operational_spec import (
    Criterion,
    RequirementLink,
    ValueSource,
)
from strategist.domain.strategy.realized_spec import RealizedSpec
from strategist.domain.strategy.stated_source import StatedSource, UnstatedSource

_CLAIMED_BY_THE_LINK = frozenset({ConstraintKind.PROPERTY, ConstraintKind.UNTYPED})


def _states(
    c: Constraint, criterion: Criterion, link: RequirementLink, name: str
) -> bool:
    if link.param == name and (c.value is None or c.kind in _CLAIMED_BY_THE_LINK):
        return True
    one = criterion.model_copy(update={"answers": [link]})
    found = grounded(
        c, RealizedSpec(search_names=[criterion.search_name], criteria=[one])
    )
    return found.status is ConstraintStatus.GROUNDED and found.realized_param == name


def stating_requirement(
    criterion: Criterion, name: str, requirements: Sequence[Constraint]
) -> Constraint | None:
    return next(
        (
            c
            for c in requirements
            for link in criterion.answers
            if link.requirement == c.id
            and link.param in (name, None)
            and _states(c, criterion, link, name)
        ),
        None,
    )


def stated_source(words: str, taxon: NamedTaxon | None = None) -> StatedSource:
    return StatedSource(words=words, taxon=taxon)


def value_source(
    value: ParamValue,
    *,
    placeholder: bool,
    unset: bool,
    stated_by: Constraint | None = None,
    card_value: ParamValue | None = None,
) -> StatedSource | Literal["chosen", "default", "card"]:
    if placeholder:
        return "default"
    if stated_by is not None:
        return stated_source(stated_by.quote or stated_by.requested_value)
    if card_value is not None and card_value == value:
        return "card"
    return "default" if unset else "chosen"


def source_kind(source: StatedSource | UnstatedSource) -> ValueSource:
    match source:
        case StatedSource():
            return "stated"
        case _:
            return source
