from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from typing import Literal

from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict, Field, JsonValue, TypeAdapter, ValidationError
from veupathdb.domain.parameters import (
    FilterClause,
    FilterValue,
    ParamValue,
    StringValue,
    same_param_value,
    value_kind,
)
from veupathdb.domain.strategy import (
    CombineOp,
    StrategyStep,
    StrategyStepNode,
    rebuild_tree,
)

from strategist.domain.count_words import counted_records
from strategist.domain.strategy.session import StrategyGraph

type JudgeKind = Literal[
    "missing_criterion", "criterion_not_removed", "other_scope", "value", "operator"
]
type CodeKind = Literal[
    "no_strategy",
    "detached",
    "no_count",
    "zero",
    "missing_search",
    "value",
    "operator",
    "organisms_differ",
    "unavailable_on_site",
    "not_reviewed",
]
type MismatchKind = CodeKind | JudgeKind

_NUMBER = re.compile(r"-?\d+(\.\d+)?([eE][-+]?\d+)?")


class UnavailableCriterion(CamelModel):
    model_config = ConfigDict(frozen=True)

    criterion: str
    query: str
    reason: Literal["no_search"]


class LackingCriteria(CamelModel):
    held: dict[str, UnavailableCriterion] = Field(default_factory=dict)

    def note(self, criterion: str, query: str, *, found: bool) -> None:
        key = plain_words(criterion)
        if found:
            self.held.pop(key, None)
        else:
            self.held[key] = UnavailableCriterion(
                criterion=criterion, query=query, reason="no_search"
            )

    def listed(self) -> list[UnavailableCriterion]:
        return list(self.held.values())


class AskedValue(CamelModel):
    search_name: str
    parameter: str
    value: JsonValue
    criterion: str = Field(
        default="",
        description="The researcher's words for the criterion this value states.",
    )


_AGAINST_THE_REQUEST: frozenset[MismatchKind] = frozenset(
    {
        "missing_criterion",
        "criterion_not_removed",
        "other_scope",
        "value",
        "operator",
        "missing_search",
    }
)


_SAID: dict[MismatchKind, str] = {
    "no_strategy": "no strategy is built",
    "detached": "a step is outside the strategy",
    "no_count": "a step has no count",
    "zero": "a step returned nothing",
    "missing_search": "a criterion is missing",
    "missing_criterion": "a criterion is missing",
    "criterion_not_removed": "a criterion that should be gone is kept",
    "other_scope": "the scope differs",
    "value": "a value differs",
    "operator": "a combine differs",
    "organisms_differ": "the organisms differ",
    "unavailable_on_site": "the site has no search for a criterion",
    "not_reviewed": "the review did not run",
}


class Mismatch(CamelModel):
    model_config = ConfigDict(frozen=True)

    kind: MismatchKind
    detail: str
    stated_in_reply: bool = Field(default=False, exclude=True)

    @property
    def against_the_request(self) -> bool:
        return self.kind in _AGAINST_THE_REQUEST


class StrategyCheck(CamelModel):
    mismatches: list[Mismatch]
    strategy: list[str]

    def against_the_request(self) -> list[Mismatch]:
        return [m for m in self.mismatches if m.against_the_request]

    def unstated_in_reply(self) -> list[Mismatch]:
        return [m for m in self.against_the_request() if not m.stated_in_reply]

    def result(self) -> str:
        """What the check found, in the words of each kind it found."""
        if not self.mismatches:
            return "Matches the request"
        said = dict.fromkeys(_SAID[m.kind] for m in self.mismatches)
        return f"Differs from the request: {', '.join(said)}"


def plain_words(text: str) -> str:
    return " ".join(text.split()).lower()


def _token(value: JsonValue) -> str:
    text = plain_words(str(value))
    return repr(float(text)) if _NUMBER.fullmatch(text) else text


def _tokens(value: JsonValue) -> frozenset[str]:
    match value:
        case list():
            return frozenset(_token(item) for item in value)
        case dict():
            return frozenset(f"{plain_words(k)}={_token(v)}" for k, v in value.items())
        case _:
            return frozenset({_token(value)})


class _AskedFilterClause(CamelModel):
    model_config = ConfigDict(frozen=True, extra="ignore")

    field: str
    value: JsonValue
    include_unknown: bool | None = None


class _AskedFilterEnvelope(CamelModel):
    model_config = ConfigDict(frozen=True, extra="ignore")

    filters: list[_AskedFilterClause]


_ASKED_FILTERS: TypeAdapter[list[_AskedFilterClause] | _AskedFilterEnvelope] = (
    TypeAdapter(list[_AskedFilterClause] | _AskedFilterEnvelope)
)


def _clause_matches(asked: _AskedFilterClause, held: FilterClause) -> bool:
    if plain_words(asked.field) != plain_words(held.field):
        return False
    if (
        asked.include_unknown is not None
        and asked.include_unknown != held.include_unknown
    ):
        return False
    dumped = held.model_dump(by_alias=True, mode="json", exclude_none=True)
    return _tokens(asked.value) == _tokens(dumped.get("value"))


def _filter_matches(asked: JsonValue, held: FilterValue) -> bool:
    try:
        parsed = _ASKED_FILTERS.validate_python(asked)
    except ValidationError:
        return False
    asked_clauses = parsed if isinstance(parsed, list) else parsed.filters
    if len(asked_clauses) != len(held.filters):
        return False
    return all(
        any(_clause_matches(clause, held_clause) for held_clause in held.filters)
        for clause in asked_clauses
    )


def _holds(parameter: str, asked: JsonValue, held: ParamValue) -> bool:
    if _tokens(asked) == _tokens(held.to_decoded()):
        return True
    if isinstance(held, FilterValue):
        return _filter_matches(asked, held)
    match asked:
        case str():
            return same_param_value(
                parameter, value_kind(held), StringValue(value=asked), held
            )
        case _:
            return False


def _roots(graph: StrategyGraph) -> list[str]:
    return [step_id for step_id in graph.steps if step_id in graph.roots]


def root_trees(graph: StrategyGraph) -> list[StrategyStepNode]:
    return [rebuild_tree(root, graph.steps) for root in _roots(graph)]


def _ordered(graph: StrategyGraph) -> list[StrategyStep]:
    return [s for root in _roots(graph) for s in graph.steps_in_tree_order(root)]


def strategy_lines(
    graph: StrategyGraph | None, counts: Mapping[str, int | None]
) -> list[str]:
    if graph is None:
        return []
    return [
        f"{s.id}: {s.display_label} | search={s.search_name} | operator={s.operator} "
        f"| inputs={s.input_ids()} | parameters="
        f"{json.dumps({k: v.to_decoded() for k, v in s.parameters.items()})} "
        f"| count={_counted(counts.get(s.id), graph.record_type)}"
        for s in _ordered(graph)
    ]


def _counted(count: int | None, record_type: str | None) -> str:
    return "None" if count is None else counted_records(count, record_type)


def _unavailable(
    unavailable: Sequence[UnavailableCriterion],
) -> dict[str, UnavailableCriterion]:
    found: dict[str, UnavailableCriterion] = {}
    for criterion in unavailable:
        found.setdefault(plain_words(criterion.criterion), criterion)
    return found


def _count_checks(
    graph: StrategyGraph, counts: Mapping[str, int | None]
) -> list[Mismatch]:
    found: list[Mismatch] = []
    for step in _ordered(graph):
        match counts.get(step.id):
            case None:
                found.append(
                    Mismatch(
                        kind="no_count", detail=f"{step.display_label} has no count."
                    )
                )
            case 0:
                found.append(
                    Mismatch(kind="zero", detail=f"{step.display_label} returns 0.")
                )
            case _:
                pass
    return found


def _value_checks(
    graph: StrategyGraph, asked: Sequence[AskedValue], lacking: Mapping[str, object]
) -> list[Mismatch]:
    found: list[Mismatch] = []
    for value in asked:
        steps = [s for s in graph.steps.values() if s.search_name == value.search_name]
        if not steps:
            if plain_words(value.criterion) not in lacking:
                found.append(
                    Mismatch(
                        kind="missing_search",
                        detail=f"No step runs {value.search_name}.",
                    )
                )
            continue
        held = [
            s.parameters[value.parameter]
            for s in steps
            if value.parameter in s.parameters
        ]
        if not any(_holds(value.parameter, value.value, h) for h in held):
            found.append(
                Mismatch(
                    kind="value",
                    detail=(
                        f"{value.search_name}.{value.parameter}: asked {value.value}, "
                        f"site holds {[h.to_decoded() for h in held]}"
                    ),
                )
            )
    return found


def _operator_checks(
    graph: StrategyGraph, operators: Sequence[CombineOp]
) -> list[Mismatch]:
    held = [s.operator for s in graph.steps.values() if s.operator is not None]
    return [
        Mismatch(kind="operator", detail=f"No combine uses {op}; held {held}.")
        for op in operators
        if op not in held
    ]


def code_checks(
    graph: StrategyGraph | None,
    counts: Mapping[str, int | None],
    asked: Sequence[AskedValue],
    operators: Sequence[CombineOp],
    unavailable: Sequence[UnavailableCriterion],
    *,
    organism_refusals: Sequence[str],
) -> list[Mismatch]:
    lacking = _unavailable(unavailable)
    reported = [
        Mismatch(
            kind="unavailable_on_site",
            detail=(
                f"No search on this site states '{c.criterion}' (looked up as "
                f"'{c.query}'). The reply must say so."
            ),
        )
        for c in lacking.values()
    ]
    if graph is None or not graph.steps:
        return [
            Mismatch(
                kind="no_strategy",
                detail="Nothing is built yet in this conversation.",
            ),
            *reported,
        ]
    detached = (
        [
            Mismatch(
                kind="detached", detail=f"The strategy has {len(graph.roots)} roots."
            )
        ]
        if len(graph.roots) != 1
        else []
    )
    return [
        *detached,
        *_count_checks(graph, counts),
        *_value_checks(graph, asked, lacking),
        *_operator_checks(graph, operators),
        *(Mismatch(kind="organisms_differ", detail=r) for r in organism_refusals),
        *reported,
    ]
