"""Whether each Strategist tool writes, and the tool names the runtime's guards key on.

The guards are generic mechanisms: one refuses a repeated read-only call, the
other gives a search-specific hint on a 404. Which tools those are is
Strategist's vocabulary, and it lives here.
"""

from __future__ import annotations

from enum import StrEnum

from assistant_core.capabilities.repetition_guard import ToolRepetitionGuard

__all__ = [
    "BUILDING_TOOLS",
    "CHECK_READS",
    "DISCOVERY_CALL_CAPS",
    "READ_ONLY_TOOLS",
    "RECORD_READS",
    "SEARCH_LOOKUP_TOOLS",
    "TOOL_EFFECTS",
    "ToolEffect",
    "build_tool_repetition_guard",
]


class ToolEffect(StrEnum):
    READS = "reads"
    WATCHES = "watches"
    WRITES = "writes"
    BUILDS = "builds"


TOOL_EFFECTS: dict[str, ToolEffect] = {
    "get_record_types": ToolEffect.READS,
    "list_searches": ToolEffect.READS,
    "search_for_searches": ToolEffect.READS,
    "browse_search_categories": ToolEffect.READS,
    "list_transforms": ToolEffect.READS,
    "read_experiment": ToolEffect.READS,
    "search_example_plans": ToolEffect.READS,
    "get_search_overview": ToolEffect.READS,
    "get_parameter_options": ToolEffect.READS,
    "request_search_inspection": ToolEffect.READS,
    "lookup_phyletic_codes": ToolEffect.READS,
    "build_phyletic_expression": ToolEffect.READS,
    "write_phyletic_expression": ToolEffect.READS,
    "check_strategy": ToolEffect.READS,
    "lookup_gene_records": ToolEffect.READS,
    "read_gene_record": ToolEffect.READS,
    "resolve_gene_ids_to_records": ToolEffect.READS,
    "get_ai_expression_summary": ToolEffect.READS,
    "list_record_columns": ToolEffect.READS,
    "read_search_table": ToolEffect.READS,
    "search_eda_studies": ToolEffect.READS,
    "describe_eda_study": ToolEffect.READS,
    "preview_eda_subset": ToolEffect.READS,
    "read_eda_statistics": ToolEffect.READS,
    "get_strategy": ToolEffect.READS,
    "get_estimated_size": ToolEffect.READS,
    "get_sample_records": ToolEffect.READS,
    "get_download_url": ToolEffect.READS,
    "read_step_ids": ToolEffect.READS,
    "list_saved_strategies": ToolEffect.READS,
    "list_gene_sets": ToolEffect.READS,
    "read_gene_set": ToolEffect.READS,
    "read_gene_ids_from_gene_set": ToolEffect.READS,
    "read_gene_ids_from_strategy": ToolEffect.READS,
    "list_my_threads": ToolEffect.READS,
    "read_my_strategies": ToolEffect.READS,
    "read_my_thread": ToolEffect.READS,
    "research_web_search": ToolEffect.READS,
    "research_literature_search": ToolEffect.READS,
    "search_memory": ToolEffect.READS,
    "list_notes": ToolEffect.READS,
    "read_note": ToolEffect.READS,
    "search_notes": ToolEffect.READS,
    "think": ToolEffect.READS,
    "read_ledger_section": ToolEffect.READS,
    "get_live_strategy_state": ToolEffect.READS,
    "list_control_sets": ToolEffect.READS,
    "read_control_set": ToolEffect.READS,
    "compare_search_variants": ToolEffect.READS,
    "count_search": ToolEffect.READS,
    "propose_readings": ToolEffect.READS,
    "count_by_column": ToolEffect.READS,
    "count_step_by_column": ToolEffect.READS,
    "step_columns": ToolEffect.READS,
    "genes_in_search": ToolEffect.READS,
    "run_control_tests_on_step": ToolEffect.READS,
    "run_control_tests_on_search": ToolEffect.READS,
    "audit_gene_evidence": ToolEffect.READS,
    "audit_gene_length": ToolEffect.READS,
    "audit_gene_split": ToolEffect.READS,
    "audit_genome_provenance": ToolEffect.READS,
    "audit_intron_support": ToolEffect.READS,
    "audit_pseudogene_anatomy": ToolEffect.READS,
    "audit_pseudogene_call": ToolEffect.READS,
    "audit_selenoprotein_end": ToolEffect.READS,
    "audit_strain_model": ToolEffect.READS,
    "rate_with_interval": ToolEffect.READS,
    "list_audit_runs": ToolEffect.WATCHES,
    "read_audit_run": ToolEffect.WATCHES,
    "list_audit_findings": ToolEffect.WATCHES,
    "read_audit_findings": ToolEffect.WATCHES,
    "plan_gene_model_audit": ToolEffect.READS,
    "frame_problem": ToolEffect.BUILDS,
    "build_strategy": ToolEffect.BUILDS,
    "edit_strategy": ToolEffect.BUILDS,
    "recover_failed_steps": ToolEffect.BUILDS,
    "verify_strategy": ToolEffect.BUILDS,
    "open_eda_analysis": ToolEffect.BUILDS,
    "set_eda_filters": ToolEffect.BUILDS,
    "run_eda_compute": ToolEffect.BUILDS,
    "run_eda_dimensionality_reduction": ToolEffect.BUILDS,
    "create_eda_step": ToolEffect.BUILDS,
    "set_criterion": ToolEffect.WRITES,
    "set_structure": ToolEffect.WRITES,
    "drop_criterion": ToolEffect.WRITES,
    "apply_operations": ToolEffect.WRITES,
    "update_leaf_params": ToolEffect.WRITES,
    "update_combine_operator": ToolEffect.WRITES,
    "update_step_metadata": ToolEffect.WRITES,
    "add_step_filter": ToolEffect.WRITES,
    "insert_saved_strategy": ToolEffect.WRITES,
    "undo_last_change": ToolEffect.WRITES,
    "replace_subtree": ToolEffect.WRITES,
    "delete_step": ToolEffect.WRITES,
    "clear_strategy": ToolEffect.WRITES,
    "rename_strategy": ToolEffect.WRITES,
    "propose_changes": ToolEffect.WRITES,
    "suggest_next_steps": ToolEffect.WRITES,
    "consult_user": ToolEffect.WRITES,
    "ask_eda_cut": ToolEffect.WRITES,
    "ask_to_read_the_account": ToolEffect.WRITES,
    "save_gene_set": ToolEffect.WRITES,
    "export_gene_set": ToolEffect.WRITES,
    "build_control_set": ToolEffect.WRITES,
    "use_control_set": ToolEffect.WRITES,
    "compare_variants_scored": ToolEffect.WRITES,
    "optimize_search_parameters": ToolEffect.WRITES,
    "separate_controls": ToolEffect.WRITES,
    "adopt_separating_strategy": ToolEffect.WRITES,
    "remember": ToolEffect.WRITES,
    "promote_to_memory": ToolEffect.WRITES,
    "note": ToolEffect.WRITES,
    "update_note": ToolEffect.WRITES,
    "delete_note": ToolEffect.WRITES,
    "pin_note": ToolEffect.WRITES,
    "unpin_note": ToolEffect.WRITES,
    "start_gene_model_audit": ToolEffect.WRITES,
    "review_audit_run": ToolEffect.WRITES,
    "record_gene_model_verdicts": ToolEffect.WRITES,
}

READ_ONLY_TOOLS: frozenset[str] = frozenset(
    name for name, effect in TOOL_EFFECTS.items() if effect is ToolEffect.READS
)

BUILDING_TOOLS: frozenset[str] = frozenset(
    name for name, effect in TOOL_EFFECTS.items() if effect is ToolEffect.BUILDS
)


# A 404 from one of these means the search name does not exist on the site,
# which needs different advice from a 404 anywhere else.
SEARCH_LOOKUP_TOOLS: frozenset[str] = frozenset(
    {
        "get_search_overview",
        "get_parameter_options",
    }
)


# Reads whose answer, for one set of arguments, no call of a run changes. A
# repeat of one in the same run is refused and names the call that answered it.
RECORD_READS: frozenset[str] = frozenset(
    {
        "read_gene_record",
        "lookup_gene_records",
        "get_ai_expression_summary",
        "resolve_gene_ids_to_records",
    }
)

# A check writes no step, so its reads of the strategy are stable for its run too.
CHECK_READS: frozenset[str] = RECORD_READS | {
    "get_sample_records",
    "get_strategy",
    "read_step_ids",
    "get_estimated_size",
}


# A catalog tool answers from a fixed catalog, so a run that keeps rephrasing
# its query reads the same source again. A research tool reads a different
# slice of an open corpus with every phrasing, so its cap bounds the spend of
# one run and nothing else. Each cap is the run's budget for one tool, whatever
# the arguments.
DISCOVERY_CALL_CAPS: dict[str, int] = {
    "search_eda_studies": 6,
    "read_experiment": 6,
    "research_web_search": 12,
    "research_literature_search": 12,
    "search_for_searches": 12,
}


def build_tool_repetition_guard() -> ToolRepetitionGuard:
    """A repetition guard that watches Strategist's read-only tools. A repeat
    ``ReadOnce`` holds joins the same streak and spends no cap."""
    return ToolRepetitionGuard(
        read_only_tools=READ_ONLY_TOOLS,
        call_caps=DISCOVERY_CALL_CAPS,
    )
