"""The words of a phrase: its runs of letters and digits, a number with the
minus sign written before it."""

from __future__ import annotations

import re

WORD = re.compile(r"(?:(?<![a-z0-9])-(?=[0-9]))?[a-z0-9]+", re.IGNORECASE)


def spelled_words(text: str) -> list[str]:
    """The words of the phrase, in its own spelling."""
    return WORD.findall(text)


def words_of(text: str) -> list[str]:
    """The words of the phrase, case-folded."""
    return [word.casefold() for word in spelled_words(text)]


__all__ = [
    "WORD",
    "spelled_words",
    "words_of",
]
