"""The requirement a card answer's own words state."""

from __future__ import annotations

from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, field

from veupathdb_mcp.catalog import list_organisms

from strategist.ai.lead.organism_reader import site_entry
from strategist.domain.clipped import clipped_text
from strategist.domain.log2_scale import stated_numbers
from strategist.domain.strategy.constraint_grounding import data_kinds_named
from strategist.domain.strategy.constraints import (
    MANY_VALUED_KINDS,
    Constraint,
    ConstraintKind,
    ConstraintSource,
    DataTypeValue,
    FoldChangeValue,
    OrganismValue,
    PercentileValue,
    RecordRole,
    RecordTypeValue,
    RequirementValue,
    SignificanceValue,
)
from strategist.domain.strategy.value_grounding import (
    stated_percentile,
    stated_significance,
)
from strategist.domain.strategy.value_source import stated_by_labels
from strategist.services.strategies.record_classes import record_class_names

LABEL_LIMIT = 120

type _Read = tuple[str, RequirementValue]


@dataclass(frozen=True)
class SiteWords:
    organisms: Sequence[str] = ()
    record_classes: Mapping[str, str] = field(default_factory=dict)


async def site_words(site_id: str, dimensions: Collection[ConstraintKind]) -> SiteWords:
    return SiteWords(
        organisms=await list_organisms(site_id)
        if ConstraintKind.ORGANISM in dimensions
        else (),
        record_classes=await record_class_names(site_id)
        if ConstraintKind.RECORD_TYPE in dimensions
        else {},
    )


type _Prior = RequirementValue | None
type _Reader = Callable[[str, SiteWords, _Prior], _Read | None]


def _organism(stated: str, site: SiteWords, prior: _Prior) -> _Read | None:
    del prior
    entry = site_entry(stated, site.organisms)
    return None if entry is None else (entry, OrganismValue(organism=entry))


def _fold(stated: str, site: SiteWords, prior: _Prior) -> _Read | None:
    del site
    match (stated_numbers(stated), prior):
        case ([fold], FoldChangeValue(direction=direction)):
            pass
        case ([fold], _):
            direction = "either"
        case _:
            return None
    value = FoldChangeValue(cut=fold.number, scale=fold.scale, direction=direction)
    return fold.words, value


def _data_type(stated: str, site: SiteWords, prior: _Prior) -> _Read | None:
    del site, prior
    match data_kinds_named(stated):
        case [(data, words)]:
            return words, DataTypeValue(data=data)
        case _:
            return None


def _percentile(stated: str, site: SiteWords, prior: _Prior) -> _Read | None:
    del site
    match prior:
        case PercentileValue(end=end):
            return stated_percentile(stated, end)
        case _:
            return stated_percentile(stated, None)


def _significance(stated: str, site: SiteWords, prior: _Prior) -> _Read | None:
    del site
    match prior:
        case SignificanceValue(statistic=statistic):
            return stated_significance(stated, statistic)
        case _:
            return stated_significance(stated, "unspecified")


def _record_type(stated: str, site: SiteWords, prior: _Prior) -> _Read | None:
    role: RecordRole = "answer"
    match prior:
        case RecordTypeValue(role=held):
            role = held
        case _:
            pass
    shown = list(site.record_classes.values())
    match [
        (segment, run)
        for segment, label in site.record_classes.items()
        if (run := stated_by_labels([label], shown, [stated]))
    ]:
        case [(segment, run)]:
            return run, RecordTypeValue(record_class=segment, role=role)
        case _:
            return None


_READERS: dict[ConstraintKind, _Reader] = {
    ConstraintKind.ORGANISM: _organism,
    ConstraintKind.FOLD_CHANGE: _fold,
    ConstraintKind.DATA_TYPE: _data_type,
    ConstraintKind.PERCENTILE: _percentile,
    ConstraintKind.STATISTICAL_THRESHOLD: _significance,
    ConstraintKind.RECORD_TYPE: _record_type,
}


def _one_value(
    dimension: ConstraintKind,
    stated: str,
    site: SiteWords,
    held: Sequence[Constraint],
) -> _Read | None:
    if dimension not in _READERS:
        return None
    prior = next((c.value for c in held if c.kind is dimension), None)
    return _READERS[dimension](stated, site, prior)


def answer_requirement(
    prompt: str,
    labels: list[str],
    note: str,
    dimension: ConstraintKind,
    site: SiteWords,
    held: Sequence[Constraint] = (),
) -> Constraint | None:
    """The words an answer states as a requirement on the question's dimension, or
    None. On a dimension of one value the words state a value when that
    dimension's reader reads exactly one in them; ``held`` are the requirements
    the question asks to replace."""
    stated = "; ".join(labels) if labels else note
    if not stated:
        return None
    label = clipped_text(prompt or stated, LABEL_LIMIT)
    if dimension in MANY_VALUED_KINDS:
        return Constraint(
            kind=dimension,
            requested_value=stated,
            label=label,
            source=ConstraintSource.USER_EXPLICIT,
            hard=True,
        )
    read = _one_value(dimension, stated, site, held)
    if read is None:
        return None
    words, value = read
    return Constraint(
        kind=dimension,
        requested_value=words,
        label=label,
        source=ConstraintSource.USER_EXPLICIT,
        quote=stated,
        hard=True,
        value=value,
    )
