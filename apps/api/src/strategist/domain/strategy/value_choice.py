from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from typing import Literal

from veupathdb.domain.parameters import VocabOption

from strategist.domain.strategy.operational_spec import BoundValue, OperationalSpec
from strategist.domain.strategy.stated_source import (
    NamedChoice,
    NamedEntry,
    SpecWords,
    StatedSource,
    inside,
)
from strategist.domain.strategy.value_source import (
    stated_by_labels,
    stated_source,
    stated_texts,
)
from strategist.domain.strategy.words import words_of

_LETTER = re.compile(r"[^\W\d_]")


def entries_named(
    vocabulary: Sequence[VocabOption], request_texts: Sequence[str]
) -> tuple[NamedEntry, ...]:
    labels = [o.display for o in vocabulary]
    runs: dict[str, tuple[str, ...]] = {}
    for option in vocabulary:
        if not _LETTER.search(option.display):
            continue
        run = stated_by_labels([option.display], labels, request_texts)
        if run:
            runs[option.value] = tuple(words_of(run))
    return tuple(
        NamedEntry(value=value, words=said)
        for value, said in runs.items()
        if not any(
            len(other) > len(said) and inside(said, other) for other in runs.values()
        )
    )


def _offered_beside(
    terms: set[str], vocabulary: Sequence[VocabOption], quotes: Sequence[str]
) -> tuple[NamedEntry, ...]:
    for quote in quotes:
        entries = entries_named(vocabulary, [quote])
        named = {entry.value for entry in entries}
        if terms & named and not named <= terms:
            return entries
    return ()


def with_choice(
    held: BoundValue,
    vocabulary: Sequence[VocabOption],
    request_texts: Sequence[str],
    offered: Sequence[str],
    reason: str,
) -> BoundValue:
    own: StatedSource | Literal["default"]
    match held.source:
        case "stated":
            own = stated_source(held.basis, held.taxon)
            messages = list(reversed(request_texts))
        case "default" if not held.placeholder:
            own = "default"
            messages = list(request_texts[-1:])
        case _:
            return held
    terms = set(stated_texts(held.value))
    if not terms & {o.value for o in vocabulary}:
        return held
    for message in messages:
        named = {entry.value for entry in entries_named(vocabulary, [message])}
        if not terms & named:
            continue
        quotes = [quote for quote in offered if quote in message]
        entries = _offered_beside(terms, vocabulary, quotes)
        if not entries:
            return held
        choice = NamedChoice(entries=entries, own=own, reason=reason)
        return held.model_copy(update={"choice": choice})
    return held


def _unjudged_words(held: BoundValue) -> str:
    match held.choice:
        case NamedChoice(own=StatedSource(words=words)):
            return words
        case NamedChoice():
            return ""
        case _:
            return held.basis if held.source == "stated" else ""


def _spec_words(values: Iterable[BoundValue]) -> SpecWords:
    every = list(values)
    return SpecWords(
        terms=frozenset(t for held in every for t in stated_texts(held.value)),
        stated=tuple(
            tuple(words_of(words)) for held in every if (words := _unjudged_words(held))
        ),
    )


def choices_judged(
    spec: OperationalSpec, criterion_id: str, bound: Mapping[str, BoundValue]
) -> dict[str, BoundValue]:
    beside = [
        held
        for c in spec.criteria
        if c.id != criterion_id
        for held in c.resolved_params.values()
    ]
    words = _spec_words([*beside, *bound.values()])
    return {name: held.judged(words) for name, held in bound.items()}


def spec_judged(spec: OperationalSpec) -> OperationalSpec:
    words = _spec_words(
        held for c in spec.criteria for held in c.resolved_params.values()
    )
    return spec.model_copy(
        update={
            "criteria": [
                c.model_copy(
                    update={
                        "resolved_params": {
                            name: held.judged(words)
                            for name, held in c.resolved_params.items()
                        }
                    }
                )
                for c in spec.criteria
            ]
        }
    )
