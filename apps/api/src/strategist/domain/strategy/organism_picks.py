from __future__ import annotations

from collections.abc import Collection, Sequence

from pydantic import ConfigDict, Field
from veupathdb.domain.parameters import (
    MultiPickValue,
    ParamValue,
    SinglePickValue,
    StringValue,
)
from veupathdb.model import CamelModel

from strategist.domain.strategy.constraints import (
    Constraint,
    ConstraintKind,
    ConstraintSource,
)
from strategist.domain.strategy.operational_spec import Criterion, OperationalSpec
from strategist.domain.strategy.organism_scope import selected_organisms
from strategist.domain.strategy.question_options import (
    SetOrganism,
    SetValues,
    TypedOption,
    option_id,
)
from strategist.domain.strategy.questions import OpenQuestion

_OFFERED = 5


class OrganismPick(CamelModel):
    model_config = ConfigDict(frozen=True)

    quote: str = Field(min_length=1)
    offered: list[str] = Field(default_factory=list, max_length=_OFFERED)
    named: list[str] = Field(default_factory=list)

    @classmethod
    def of(cls, quote: str, organisms: Sequence[str]) -> OrganismPick:
        return cls(
            quote=quote, offered=list(organisms[:_OFFERED]), named=list(organisms)
        )

    def met_by(self, requirement: Constraint, criteria: Sequence[Criterion]) -> bool:
        return any(
            c.links(requirement.id) and set(ran) <= set(self.named)
            for c in criteria
            if (ran := selected_organisms(c) or c.dataset_organisms)
        )


def unnamed_organisms(requirements: Sequence[Constraint]) -> list[Constraint]:
    return [
        c
        for c in requirements
        if c.kind is ConstraintKind.ORGANISM
        and c.organism is None
        and c.source is ConstraintSource.USER_EXPLICIT
    ]


def _option(requirement: Constraint, entry: str) -> TypedOption:
    return TypedOption(
        id=option_id(entry),
        label=entry,
        binding=SetOrganism(constraint_id=requirement.id, organism=entry),
    )


def _question(requirement: Constraint, pick: OrganismPick) -> OpenQuestion:
    offered = pick.offered if len(pick.offered) > 1 else []
    return OpenQuestion(
        question=f'Which organism of this site do you mean by "{pick.quote}"?',
        dimension=ConstraintKind.ORGANISM,
        requirement_ids=[requirement.id],
        options=[_option(requirement, entry) for entry in offered],
    )


def asked_organisms(
    requirements: Sequence[Constraint],
    picks: Sequence[OrganismPick],
    criteria: Sequence[Criterion],
) -> list[tuple[Constraint, OrganismPick]]:
    by_quote = {pick.quote: pick for pick in picks}
    return [
        (c, by_quote[c.quote])
        for c in unnamed_organisms(requirements)
        if c.quote in by_quote and not by_quote[c.quote].met_by(c, criteria)
    ]


def organism_questions(
    requirements: Sequence[Constraint],
    picks: Sequence[OrganismPick],
    criteria: Sequence[Criterion],
) -> list[OpenQuestion]:
    return [
        _question(c, pick) for c, pick in asked_organisms(requirements, picks, criteria)
    ]


def _restated(
    held: ParamValue, meant: Collection[str], organism: str
) -> str | list[str] | None:
    match held:
        case MultiPickValue(values=values):
            kept = list(dict.fromkeys(organism if v in meant else v for v in values))
            return None if kept == values else kept
        case SinglePickValue(value=value) | StringValue(value=value):
            return organism if value in meant else None
        case _:
            return None


def organism_restatements(
    spec: OperationalSpec,
    asked: Sequence[Constraint],
    picks: Sequence[OrganismPick],
    organism: str,
) -> list[SetValues]:
    quotes = {c.quote for c in asked}
    meant = {c.requested_value for c in asked} | {
        entry for pick in picks if pick.quote in quotes for entry in pick.named
    }
    restated = [
        (c.id, name, _restated(c.param_values[name], meant, organism))
        for c in spec.criteria
        if (name := c.organism_param) is not None and name in c.param_values
    ]
    return [
        SetValues(criterion_id=criterion_id, params={name: wire})
        for criterion_id, name, wire in restated
        if wire is not None
    ]


__all__ = [
    "OrganismPick",
    "asked_organisms",
    "organism_questions",
    "organism_restatements",
    "unnamed_organisms",
]
