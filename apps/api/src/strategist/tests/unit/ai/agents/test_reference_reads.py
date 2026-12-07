from __future__ import annotations

import pytest

from strategist.ai.agents.tool_declarations import REFERENCE_READS, TOOL_EFFECTS
from strategist.ai.agents.tool_effect import ToolDeclaration, ToolEffect
from strategist.domain.work_lines import ToolWords


def test_the_schema_reads_are_the_reference_reads() -> None:
    assert (
        frozenset(
            {"get_search_overview", "get_parameter_options", "list_record_columns"}
        )
        == REFERENCE_READS
    )


def test_every_reference_read_is_declared_a_read() -> None:
    assert {name: TOOL_EFFECTS[name] for name in REFERENCE_READS} == dict.fromkeys(
        REFERENCE_READS, ToolEffect.READS
    )


def test_a_tool_that_does_not_read_is_never_a_reference() -> None:
    with pytest.raises(ValueError, match="a reference is a read"):
        ToolDeclaration(
            effect=ToolEffect.WRITES,
            words=ToolWords(verb="Set", one="a value", doing="Setting", base="Set"),
            reference=True,
        )
