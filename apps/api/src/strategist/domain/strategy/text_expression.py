"""A free-text expression the site search reads: operands joined by operator
words, each operand a run of words."""

from __future__ import annotations

import itertools
import re
from collections.abc import Iterator, Sequence

from pydantic import BaseModel, ConfigDict

from strategist.domain.strategy.constraints import Constraint, TextValue

_OPERATORS = frozenset({"AND", "OR", "NOT"})
# A text that holds one of these is grouped by its writer.
_GROUPING = frozenset('"()')
_WILDCARD = "*"
_QUOTED = re.compile(r'"([^"]*)"')


def _unquoted(quoted: re.Match[str]) -> str:
    """The quoted run without its quotes when it is several words."""
    inner = quoted.group(1)
    return inner if len(inner.split()) > 1 else quoted.group(0)


def _phrased(operand: list[str]) -> str:
    """The operand quoted when it is several words and holds no wildcard."""
    text = " ".join(operand)
    if len(operand) > 1 and not any(_WILDCARD in word for word in operand):
        return f'"{text}"'
    return text


class TextExpression(BaseModel):
    """One text as written, read as operands joined by operator words."""

    model_config = ConfigDict(frozen=True)

    text: str

    def phrase_reading(self) -> str | None:
        """The text with each operand of several words quoted, else None when
        no operand is quoted or the writer grouped the text."""
        if _GROUPING & set(self.text):
            return None
        runs = [
            list(words)
            for _, words in itertools.groupby(
                self.text.split(), key=lambda word: word in _OPERATORS
            )
        ]
        read = " ".join(
            " ".join(run) if run[0] in _OPERATORS else _phrased(run) for run in runs
        )
        return None if read == " ".join(self.text.split()) else read

    def words_reading(self) -> str | None:
        """The text with the quotes around each phrase of several words removed,
        else None when the text quotes no such phrase."""
        read = _QUOTED.sub(_unquoted, self.text)
        return None if read == self.text else read


def _exact_phrases(requirements: Sequence[Constraint]) -> Iterator[str]:
    for c in requirements:
        match c.value:
            case TextValue(phrase=phrase, exact=True):
                yield phrase
            case _:
                pass


def unquoted_phrase_refusal(
    name: str, search_name: str, text: str, requirements: Sequence[Constraint]
) -> str | None:
    quoted = TextExpression(text=text).phrase_reading()
    if quoted is None:
        return None
    held = quoted.casefold()
    asked = next(
        (
            phrase
            for phrase in _exact_phrases(requirements)
            if f'"{" ".join(phrase.split()).casefold()}"' in held
        ),
        None,
    )
    if asked is None:
        return None
    return (
        f"{name} on {search_name}: the request asks for the exact phrase "
        f"'{asked}', so the term is quoted: {quoted}; an unquoted term matches "
        "any of its words."
    )


__all__ = ["TextExpression", "unquoted_phrase_refusal"]
