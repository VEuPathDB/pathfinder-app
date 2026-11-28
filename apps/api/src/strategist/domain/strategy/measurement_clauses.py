"""The measurements a criterion holds, each as the clause a reader is shown."""

from __future__ import annotations

from veupathdb.domain.parameters import MultiPickValue, ParamValue

from strategist.domain.count_words import counted
from strategist.domain.strategy.measurement_kinds import TAKEN_FROM_A_READ
from strategist.domain.strategy.operational_spec import (
    Criterion,
    Measurement,
    ValueSource,
)
from strategist.domain.strategy.value_binding import plain_value

_SET_BY: dict[ValueSource, str] = {
    "default": "the site's default of",
    "chosen": "the chosen",
    "stated": "the stated",
    "card": "the answered",
    "held": "the strategy's",
}


_NOT_MEASURED = "not measured"
_OTHER_NOT_READ = "count not read within the budget"
_STRAIN_KINDS = frozenset({"any_strain", "all_strains"})
# A pick of more values than this is named by its size: the row shows it whole.
_NAMED_WHOLE = 3


def shown_value(value: ParamValue) -> str:
    """The value as a clause or a caveat names it."""
    match value:
        case MultiPickValue(values=picks) if len(picks) > _NAMED_WHOLE:
            return f"{len(picks)} values"
        case _:
            return plain_value(value)


def _records(count: int | None, noun: str) -> str:
    return _NOT_MEASURED if count is None else counted(count, noun)


def _other(count: int | None) -> str:
    return _NOT_MEASURED if count is None else f"{count:,}"


def _counted(
    criterion: Criterion, m: Measurement, at: str, other: str, noun: str
) -> str:
    """The count at the bound value, then the count at the other reading."""
    name = criterion.display_name_of(m.param)
    if criterion.result_count is None:
        return f"{name} {other}: {_records(m.count, noun)}"
    shown = _records(criterion.result_count, noun)
    return f"{name} {at}: {shown}; {other}: {_other(m.count)}"


def _worded(criterion: Criterion, m: Measurement, noun: str) -> str | None:
    """The clause of a measurement that holds words, not another count."""
    bound = criterion.resolved_params[m.param]
    name = criterion.display_name_of(m.param)
    match m.kind:
        case "bound_count" if m.count is not None:
            return (
                f"{name} at {_SET_BY[bound.source]} {shown_value(bound.value)}: "
                f"{_records(m.count, noun)}; its other readings: {_NOT_MEASURED}"
            )
        case "bound_count":
            return f"{name} at {_SET_BY[bound.source]} {shown_value(bound.value)}: {_NOT_MEASURED}"
        case "options_not_taken":
            taken = ", ".join(m.unchosen) or f"{m.unchosen_count:,} options"
            return f"{name} did not take {taken}"
        case "not_measurable":
            return f"{name}: not measurable, {m.reading}"
        case "vocabulary_label":
            return f"{name} {m.reading} is labelled {m.label!r}"
        case _:
            return None


def _took(name: str, taken: int, unchosen: int) -> str:
    return f"{name} took {taken:,} of the {taken + unchosen:,} entries"


def _cut(criterion: Criterion, m: Measurement) -> str | None:
    """The clause of a pick taken from a read: a list that showed part of what
    matched, a lookup, or a picked label that holds no word of the lookup; or
    of a pick that took every option."""
    name = criterion.display_name_of(m.param)
    matching = f"that match {m.reading}" if m.reading else "of its vocabulary"
    match m.kind, m.count:
        case "picked_from_a_cut_list", int(taken):
            return (
                f"{_took(name, taken, m.unchosen_count)} {matching}; the list it "
                "was picked from showed only part of them"
            )
        case "picked_from_a_lookup", int(taken):
            return f"{_took(name, taken, m.unchosen_count)} {matching}"
        case "label_without_the_concept", _:
            return f"{name} took {m.label!r}, whose label holds no word of {m.reading}"
        case "every_option_taken", _:
            return f"{name} took {m.reading}"
        case _:
            return None


# The other reading of a value counted as it is written, by measurement kind.
_AS_VALUE_READINGS = {
    "wildcard_phrase": "as {}",
    "site_default": "at the site's default, {}",
}
_WORDS = "as any of its words"
_PHRASE = "as the phrase"
# The bound text's reading, then the other reading of it, by measurement kind.
_TEXT_READINGS = {
    "phrase_reading": (_WORDS, _PHRASE),
    "words_reading": (_PHRASE, _WORDS),
}


def _clause(criterion: Criterion, m: Measurement, noun: str) -> str:
    worded = _worded(criterion, m, noun) or _cut(criterion, m)
    if worded is not None:
        return worded
    bound = criterion.resolved_params[m.param]
    name = criterion.display_name_of(m.param)
    value = shown_value(bound.value)
    match m.kind:
        case "loosest_bound" | "reading":
            at = f"at {_SET_BY[bound.source]} {value}"
            return _counted(criterion, m, at, f"at {m.reading}", noun)
        case "wildcard_phrase" | "site_default":
            other = _AS_VALUE_READINGS[m.kind].format(m.reading)
            return _counted(criterion, m, f"as {value}", other, noun)
        case "phrase_reading" | "words_reading":
            at, other = _TEXT_READINGS[m.kind]
            return _counted(criterion, m, at, other, noun)
        case "site_search_reach":
            return f"the site search finds {_records(m.count, noun)} for {m.reading}"
        case _:
            return f"{name} with an ortholog in {m.reading}: {_records(m.count, noun)}"


def _read_by_a_group(criterion: Criterion, m: Measurement) -> bool:
    return criterion.genome_group is not None and m.kind in _STRAIN_KINDS


def _strain_count(criterion: Criterion, kind: str) -> int | None:
    return next((m.count for m in criterion.measurements if m.kind == kind), None)


def genome_reading_clauses(criterion: Criterion, *, noun: str) -> list[str]:
    group = criterion.genome_group
    if group is None:
        return []
    one = _strain_count(criterion, "any_strain")
    whole = _strain_count(criterion, "all_strains")
    built, other = (one, whole) if group.at_least_one else (whole, one)
    head = f"Built as {group.built_words}"
    said = head if built is None else f"{head}: {counted(built, noun)}"
    tail = _OTHER_NOT_READ if other is None else f"{other:,}"
    return [f"{said}; {group.other_words}: {tail}"]


def measurement_clauses(criterion: Criterion, *, noun: str) -> list[str]:
    """One clause per measurement of a value the criterion still binds, its
    counts in ``noun``, and the clause of its genome reading."""
    return [
        *genome_reading_clauses(criterion, noun=noun),
        *(
            _clause(criterion, m, noun)
            for m in criterion.measurements
            if m.param in criterion.resolved_params
            and not _read_by_a_group(criterion, m)
        ),
    ]


# The kinds of a pick taken from a vocabulary read, shown whoever set the value.
# The label is the row's label, and a label gap is a caveat of its own.
_SHOWN_ELSEWHERE = frozenset({"vocabulary_label", "label_without_the_concept"})


def read_pick_clauses(criterion: Criterion, param: str, *, noun: str) -> list[str]:
    """The clause of a pick taken from a vocabulary read, whoever set the value."""
    if param not in criterion.resolved_params:
        return []
    return [
        _clause(criterion, m, noun)
        for m in criterion.measurements
        if m.param == param and m.kind in TAKEN_FROM_A_READ
    ]


def counted_clauses(criterion: Criterion, param: str, *, noun: str) -> list[str]:
    """The clauses of the counted measurements of one value the criterion binds.

    A value a count measures is never shown as not measurable.
    """
    if param not in criterion.resolved_params:
        return []
    held = [m for m in criterion.measurements if m.param == param]
    counted = any(m.count is not None for m in held)
    return [
        _clause(criterion, m, noun)
        for m in held
        if m.kind not in _SHOWN_ELSEWHERE
        and not _read_by_a_group(criterion, m)
        and not (counted and m.kind == "not_measurable")
    ]
