"""The proposed values of one set_criterion call, and the retries they earn."""

from __future__ import annotations

from dataclasses import dataclass, field

from pydantic import JsonValue
from veupathdb.domain import SearchContext
from veupathdb.domain.parameters import (
    KeptValue,
    ParamValue,
    StringValue,
    stated_form,
)

from strategist.domain.refusal import Problems
from strategist.domain.strategy.operational_spec import BoundValue
from strategist.domain.strategy.value_binding import pick_terms


@dataclass(frozen=True)
class CriterionCall:
    """The one call's identity, carried through the checks it drives: the
    values as stated, and as their parameters read them."""

    criterion_id: str
    search_name: str
    text: str
    params: dict[str, JsonValue]
    values: dict[str, ParamValue] = field(default_factory=dict)
    held: dict[str, BoundValue] = field(default_factory=dict)
    held_names: frozenset[str] = frozenset()

    def terms(self, name: str) -> list[str]:
        return pick_terms(self.values[name]) if name in self.values else []


def _kept(value: ParamValue) -> bool:
    match stated_form(value):
        case KeptValue():
            return True
        case _:
            return False


def _placed(problems: Problems, call: CriterionCall, search: SearchContext) -> Problems:
    return problems.under(criterion=call.criterion_id, search=search.search_name)


def _said(value: ParamValue) -> str | list[str]:
    match value:
        case StringValue(value=text):
            return text
        case _:
            return pick_terms(value)


_PHYLETIC_ADVICE = (
    "A genus or common name is not a node: name a species or a clade code from "
    "the included_species / excluded_species vocabulary on the sheet, or call "
    "lookup_phyletic_codes(query)."
)
