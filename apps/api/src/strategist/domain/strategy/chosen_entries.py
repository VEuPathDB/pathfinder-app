from __future__ import annotations

from collections.abc import Collection, Sequence
from typing import Final

from pydantic import ConfigDict, Field
from veupathdb.model import CamelModel

from strategist.domain.strategy.constraints import (
    STRATEGY_SCOPES,
    Constraint,
    ConstraintSource,
)
from strategist.domain.strategy.operational_spec import Criterion, OperationalSpec
from strategist.domain.strategy.option_labels import option_label, value_reading
from strategist.domain.strategy.question_options import (
    SetValues,
    TypedOption,
    option_id,
)
from strategist.domain.strategy.questions import OpenQuestion
from strategist.domain.strategy.value_binding import pick_terms

ENTRY_FLOOR: Final = 0.8
ENTRY_KEEPS: Final = "all"
_LEAST_ENTRIES = 2
_LISTED = 7

type EntryKey = tuple[str, tuple[str, ...]]


class ChosenEntries(CamelModel):
    model_config = ConfigDict(frozen=True)

    criterion_id: str
    param: str
    display_name: str
    phrase: str
    requirement_id: str
    entries: list[str] = Field(min_length=_LEAST_ENTRIES)
    labels: list[str]

    @property
    def key(self) -> EntryKey:
        return (self.phrase, tuple(sorted(self.entries)))


def keeps_the_entries(choice: str, confidence: float) -> bool:
    return choice == ENTRY_KEEPS and confidence >= ENTRY_FLOOR


def _phrase_of(
    criterion: Criterion, param: str, stated: dict[str, Constraint]
) -> Constraint | None:
    named = [a.requirement for a in criterion.answers if a.param == param]
    unnamed = [a.requirement for a in criterion.answers if a.param is None]
    found = [r for r in dict.fromkeys(named or unnamed) if r in stated]
    return stated[found[0]] if len(found) == 1 else None


def _takes_every_option(criterion: Criterion, param: str) -> bool:
    return any(
        m.kind == "every_option_taken" and m.param == param
        for m in criterion.measurements
    )


def chosen_entries(
    spec: OperationalSpec, requirements: Sequence[Constraint]
) -> list[ChosenEntries]:
    stated = {
        c.id: c
        for c in requirements
        if c.source is ConstraintSource.USER_EXPLICIT
        and c.quote
        and c.kind not in STRATEGY_SCOPES
    }
    found: list[ChosenEntries] = []
    for criterion in spec.criteria:
        for name, held in criterion.resolved_params.items():
            terms = pick_terms(held.value)
            requirement = _phrase_of(criterion, name, stated)
            if (
                held.source != "chosen"
                or held.value.type != "multi-pick-vocabulary"
                or len(terms) < _LEAST_ENTRIES
                or requirement is None
                or _takes_every_option(criterion, name)
            ):
                continue
            found.append(
                ChosenEntries(
                    criterion_id=criterion.id,
                    param=name,
                    display_name=criterion.display_name_of(name),
                    phrase=requirement.quote,
                    requirement_id=requirement.id,
                    entries=terms,
                    labels=[value_reading(criterion, name, t) for t in terms],
                )
            )
    return found


def _option(label: str, chosen: ChosenEntries, terms: list[str]) -> TypedOption:
    return TypedOption(
        id=option_id(label),
        label=label,
        binding=SetValues(
            criterion_id=chosen.criterion_id, params={chosen.param: terms}
        ),
    )


def _question(chosen: ChosenEntries, criterion: Criterion, noun: str) -> OpenQuestion:
    each = [
        _option(option_label(criterion, chosen.param, t, noun=noun), chosen, [t])
        for t in chosen.entries[:_LISTED]
    ]
    every = _option(f"Any of the {len(chosen.entries)} entries", chosen, chosen.entries)
    return OpenQuestion(
        question=f'Which {chosen.display_name} entry does "{chosen.phrase}" mean?',
        criterion_id=chosen.criterion_id,
        requirement_ids=[chosen.requirement_id],
        options=[*each, every],
    )


def entry_questions(
    spec: OperationalSpec,
    requirements: Sequence[Constraint],
    *,
    kept: Collection[EntryKey],
    noun: str,
) -> list[OpenQuestion]:
    by_id = {c.id: c for c in spec.criteria}
    return [
        _question(chosen, by_id[chosen.criterion_id], noun)
        for chosen in chosen_entries(spec, requirements)
        if chosen.key not in kept
    ]
