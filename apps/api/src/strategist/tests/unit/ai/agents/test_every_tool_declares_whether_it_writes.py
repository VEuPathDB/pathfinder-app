from __future__ import annotations

from strategist.ai.agents.tool_vocabulary import (
    BUILDING_TOOLS,
    READ_ONLY_TOOLS,
    TOOL_EFFECTS,
    ToolEffect,
)
from strategist.ai.audit.check_tools import CHECK_TOOL_NAMES
from strategist.ai.audit.run_tools import READ_TOOL_NAMES
from strategist.tests._support.tool_names import all_tool_names

_READS = frozenset(
    {
        "list_transforms",
        "browse_search_categories",
        "resolve_gene_ids_to_records",
        "preview_eda_subset",
        *CHECK_TOOL_NAMES,
        *READ_TOOL_NAMES,
    }
)


def test_every_tool_an_agent_offers_declares_whether_it_writes() -> None:
    assert set(TOOL_EFFECTS) ^ all_tool_names() == set()


def test_the_catalog_record_eda_and_audit_reads_write_nothing() -> None:
    assert {name: TOOL_EFFECTS[name] for name in _READS} == dict.fromkeys(
        _READS, ToolEffect.READS
    )


def test_the_reads_and_the_building_tools_come_from_the_declarations() -> None:
    assert (
        frozenset(n for n, e in TOOL_EFFECTS.items() if e is ToolEffect.READS),
        frozenset(n for n, e in TOOL_EFFECTS.items() if e is ToolEffect.BUILDS),
    ) == (READ_ONLY_TOOLS, BUILDING_TOOLS)
