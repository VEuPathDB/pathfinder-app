from __future__ import annotations

from strategist.ai.agents.tool_vocabulary import (
    BUILDING_TOOLS,
    READ_ONLY_TOOLS,
    TOOL_EFFECTS,
    ToolEffect,
)
from strategist.ai.audit.check_tools import CHECK_TOOL_NAMES
from strategist.tests._support.tool_names import all_tool_names

_READS = frozenset(
    {
        "list_transforms",
        "browse_search_categories",
        "resolve_gene_ids_to_records",
        "preview_eda_subset",
        *CHECK_TOOL_NAMES,
        "plan_gene_model_audit",
    }
)
_AUDIT_STATE_READS = frozenset(
    {"list_audit_runs", "read_audit_run", "list_audit_findings", "read_audit_findings"}
)
_WRITES = frozenset({"set_criterion", "consult_user", "start_gene_model_audit"})
_BUILDS = frozenset({"frame_problem", "build_strategy", "edit_strategy"})


def test_every_tool_an_agent_offers_declares_whether_it_writes() -> None:
    assert set(TOOL_EFFECTS) ^ all_tool_names() == set()


def test_the_catalog_record_eda_and_audit_check_reads_write_nothing() -> None:
    assert {name: TOOL_EFFECTS[name] for name in _READS} == dict.fromkeys(
        _READS, ToolEffect.READS
    )


def test_a_read_of_a_running_audit_is_never_held_as_answered() -> None:
    assert (
        {name: TOOL_EFFECTS[name] for name in _AUDIT_STATE_READS},
        _AUDIT_STATE_READS & READ_ONLY_TOOLS,
    ) == (dict.fromkeys(_AUDIT_STATE_READS, ToolEffect.WATCHES), frozenset())


def test_the_reads_hold_no_writing_or_building_tool() -> None:
    assert (
        _READS <= READ_ONLY_TOOLS,
        (_WRITES | _BUILDS) & READ_ONLY_TOOLS,
        _BUILDS <= BUILDING_TOOLS,
        (_WRITES | _READS) & BUILDING_TOOLS,
    ) == (True, frozenset(), True, frozenset())
