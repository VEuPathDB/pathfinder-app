from __future__ import annotations

from strategist.ai.agents.tool_declarations import TOOL_EFFECTS
from strategist.ai.agents.tool_effect import ToolEffect
from strategist.ai.agents.tool_vocabulary import READ_ONLY_TOOLS
from strategist.ai.audit.check_tools import CHECK_TOOL_NAMES
from strategist.tests._support.tool_names import all_tool_names

_READS = frozenset(
    {
        "list_transforms",
        "preview_eda_subset",
        *CHECK_TOOL_NAMES,
        "plan_gene_model_audit",
        "read_result_table",
    }
)
_AUDIT_STATE_READS = frozenset(
    {"list_audit_runs", "read_audit_run", "list_audit_findings", "read_audit_findings"}
)
_SEARCHES = frozenset(
    {
        "count_search",
        "genes_in_search",
        "compare_search_variants",
        "propose_readings",
        "count_by_column",
        "count_step_by_column",
        "run_control_tests_on_step",
        "run_enrichment",
    }
)
_ASKS = frozenset(
    {
        "consult_user",
        "ask_eda_cut",
        "ask_to_read_the_account",
        "suggest_next_steps",
        "suggest_questions",
    }
)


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


def test_a_search_is_read_only_and_an_action() -> None:
    assert (
        {name: TOOL_EFFECTS[name] for name in _SEARCHES},
        _SEARCHES <= READ_ONLY_TOOLS,
        {
            (TOOL_EFFECTS[name].reads, TOOL_EFFECTS[name].draws_a_line)
            for name in _SEARCHES
        },
    ) == (dict.fromkeys(_SEARCHES, ToolEffect.SEARCHES), True, {(False, True)})


def test_a_question_to_the_researcher_asks_and_counts_as_a_write() -> None:
    assert (
        {name: TOOL_EFFECTS[name] for name in _ASKS},
        _ASKS & READ_ONLY_TOOLS,
        {TOOL_EFFECTS[name].draws_a_line for name in _ASKS},
    ) == (dict.fromkeys(_ASKS, ToolEffect.ASKS), frozenset(), {False})


def test_only_a_question_draws_no_work_line_and_only_reads_read() -> None:
    assert {effect: (effect.reads, effect.draws_a_line) for effect in ToolEffect} == {
        ToolEffect.READS: (True, True),
        ToolEffect.WATCHES: (True, True),
        ToolEffect.SEARCHES: (False, True),
        ToolEffect.WRITES: (False, True),
        ToolEffect.BUILDS: (False, True),
        ToolEffect.ASKS: (False, False),
    }
