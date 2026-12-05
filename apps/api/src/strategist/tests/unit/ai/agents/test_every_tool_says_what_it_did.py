from __future__ import annotations

from strategist.ai.agents.tool_vocabulary import TOOL_EFFECTS
from strategist.ai.agents.tool_words import TOOL_WORDS


def test_every_tool_with_an_effect_has_its_words() -> None:
    assert set(TOOL_WORDS) ^ set(TOOL_EFFECTS) == set()


def test_the_words_are_plain_ascii_with_no_digit() -> None:
    said = [
        word
        for words in TOOL_WORDS.values()
        for word in (words.verb, words.one, words.many)
    ]

    assert [w for w in said if not w.isascii() or any(c.isdigit() for c in w)] == []


def test_a_read_of_three_gene_records_is_counted_in_the_plural() -> None:
    assert TOOL_WORDS["read_gene_record"].counted(3) == "Read 3 gene records"
