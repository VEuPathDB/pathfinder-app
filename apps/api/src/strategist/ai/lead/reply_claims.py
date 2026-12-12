"""What a reply's prose claims, and the internal names a runtime summary must
not print.

Pure text reading. The turn contract joins these readings to the record of the
turn; nothing here knows what the turn did.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

from assistant_core.graph.tool_summary import pluralize

from strategist.domain.column_fit import COLUMN_FIT_COUNTS
from strategist.domain.count_words import counted_noun

_CLAUSE_END = re.compile(r"[.!?;\n]")


def _noun_alternation(word: str) -> str:
    plural = pluralize(word)
    if plural == word:
        return re.escape(word)
    return f"(?:{re.escape(plural)}|{re.escape(word)})"


def counts_named_as(prose: str, noun: str, *, instead_of: str) -> list[int]:
    """Every count the prose names with ``noun``, in order.

    A few words may stand between the count and the noun, as in "479
    Plasmodium falciparum 3D7 transcripts", but no other number and no
    ``instead_of``. A word holds a letter; a number holds none.
    """
    word = r"(?=[\w.-]*[A-Za-z])[\w][\w.-]*"
    between = rf"(?:(?!{_noun_alternation(instead_of)}\b){word}\**\s+){{0,4}}?"
    # The digits of a decimal, such as a similarity score, are no count.
    named = re.compile(
        rf"(?<![\d.])\b(\d[\d,]*)\**\s+{between}\**{_noun_alternation(noun)}\b",
        re.IGNORECASE,
    )
    return [int(match.group(1).replace(",", "")) for match in named.finditer(prose)]


def counts_in_the_wrong_unit(
    prose: str, record_type: str, held: Iterable[int]
) -> list[int]:
    """Each count of ``held`` the prose names in ``record_type``, once, when the
    site counts that record type in another noun. A column fit row counts in
    the column's own unit, so its counts are not read."""
    noun = counted_noun(record_type)
    if not record_type or noun == record_type:
        return []
    holds = set(held)
    outside_fits = COLUMN_FIT_COUNTS.sub(" ", prose)
    named = counts_named_as(outside_fits, record_type, instead_of=noun)
    return [count for count in dict.fromkeys(named) if count in holds]
