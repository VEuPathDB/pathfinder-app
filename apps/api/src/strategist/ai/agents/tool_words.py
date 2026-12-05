from __future__ import annotations

from typing import Final

from strategist.domain.work_lines import ToolWords


def _w(verb: str, one: str, many: str) -> ToolWords:
    return ToolWords(verb=verb, one=one, many=many)


_AUDITED: Final = _w("Checked", "a gene model", "gene models")
_AUDIT: Final = _w("Read", "the audit", "audits")

TOOL_WORDS: Final[dict[str, ToolWords]] = {
    "get_record_types": _w("Read", "the record types", "record type lists"),
    "search_for_searches": _w("Looked up", "searches", "search lookups"),
    "list_transforms": _w("Read", "the transforms", "transform lists"),
    "read_experiment": _w("Read", "an experiment", "experiments"),
    "get_search_overview": _w("Read", "a search", "searches"),
    "get_parameter_options": _w("Read", "a search's values", "searches' values"),
    "lookup_phyletic_codes": _w("Looked up", "species codes", "species code lists"),
    "write_phyletic_expression": _w("Wrote", "a species pattern", "species patterns"),
    "check_strategy": _w("Checked", "the strategy", "strategy checks"),
    "lookup_gene_records": _w("Looked up", "genes", "gene lookups"),
    "read_gene_record": _w("Read", "a gene record", "gene records"),
    "get_ai_expression_summary": _w(
        "Read", "an expression summary", "expression summaries"
    ),
    "list_record_columns": _w("Read", "the record columns", "column lists"),
    "read_search_table": _w("Read", "a search table", "search tables"),
    "search_eda_studies": _w("Looked up", "studies", "study lookups"),
    "describe_eda_study": _w("Read", "a study", "studies"),
    "preview_eda_subset": _w("Previewed", "samples", "sample previews"),
    "read_eda_statistics": _w("Read", "study statistics", "study statistics"),
    "get_strategy": _w("Read", "the strategy", "strategies"),
    "get_download_url": _w("Read", "a download link", "download links"),
    "read_step_ids": _w("Read", "a step's genes", "steps' genes"),
    "list_gene_sets": _w("Read", "your gene sets", "gene set lists"),
    "read_gene_set": _w("Read", "a gene set", "gene sets"),
    "read_gene_ids_from_gene_set": _w("Read", "a gene set's genes", "gene sets"),
    "read_gene_ids_from_strategy": _w("Read", "a strategy's genes", "strategies"),
    "list_my_threads": _w("Read", "your conversations", "conversation lists"),
    "read_my_strategies": _w("Read", "your strategies", "strategy lists"),
    "read_my_thread": _w("Read", "a conversation", "conversations"),
    "research_web_search": _w("Searched", "the web", "web searches"),
    "research_literature_search": _w(
        "Searched", "the literature", "literature searches"
    ),
    "search_memory": _w("Read", "your notes", "note searches"),
    "get_live_strategy_state": _w("Read", "the strategy", "strategy reads"),
    "list_control_sets": _w("Read", "the control sets", "control set lists"),
    "read_control_set": _w("Read", "a control set", "control sets"),
    "compare_search_variants": _w("Compared", "search variants", "variant sets"),
    "count_search": _w("Counted", "a search", "searches"),
    "propose_readings": _w("Counted", "plans", "plan sets"),
    "count_by_column": _w("Counted", "a search by column", "searches by column"),
    "count_step_by_column": _w("Counted", "a step by column", "steps by column"),
    "step_columns": _w("Read", "a step's columns", "steps' columns"),
    "genes_in_search": _w("Read", "a search's genes", "searches' genes"),
    "run_control_tests_on_step": _w("Tested", "a step on controls", "steps"),
    "audit_gene_evidence": _AUDITED,
    "audit_gene_length": _AUDITED,
    "audit_gene_split": _AUDITED,
    "audit_genome_provenance": _w("Checked", "a genome", "genomes"),
    "audit_intron_support": _AUDITED,
    "audit_pseudogene_anatomy": _AUDITED,
    "audit_pseudogene_call": _AUDITED,
    "audit_selenoprotein_end": _AUDITED,
    "audit_strain_model": _AUDITED,
    "rate_with_interval": _w("Rated", "a finding", "findings"),
    "list_audit_runs": _w("Read", "your audits", "audit lists"),
    "read_audit_run": _AUDIT,
    "list_audit_findings": _w("Read", "the findings", "finding lists"),
    "read_audit_findings": _w("Read", "the findings", "finding lists"),
    "plan_gene_model_audit": _w("Planned", "an audit", "audits"),
    "build_strategy": _w("Built", "the strategy", "strategies"),
    "open_eda_analysis": _w("Opened", "a study", "studies"),
    "set_eda_filters": _w("Filtered", "samples", "sample sets"),
    "run_eda_compute": _w("Ran", "a comparison", "comparisons"),
    "run_eda_dimensionality_reduction": _w("Ran", "a PCA", "PCAs"),
    "create_eda_step": _w("Added", "a study step", "study steps"),
    "apply_operations": _w("Changed", "the strategy", "strategies"),
    "update_leaf_params": _w("Changed", "a step's values", "steps' values"),
    "update_combine_operator": _w("Changed", "a combine", "combines"),
    "update_step_metadata": _w("Renamed", "a step", "steps"),
    "add_step_filter": _w("Filtered", "a step", "steps"),
    "insert_saved_strategy": _w("Inserted", "a saved strategy", "saved strategies"),
    "undo_last_change": _w("Undid", "the last change", "changes"),
    "replace_subtree": _w("Replaced", "part of the strategy", "parts"),
    "delete_step": _w("Removed", "a step", "steps"),
    "clear_strategy": _w("Cleared", "the strategy", "strategies"),
    "rename_strategy": _w("Renamed", "the strategy", "strategies"),
    "suggest_next_steps": _w("Offered", "next steps", "next steps"),
    "suggest_questions": _w("Offered", "questions", "questions"),
    "consult_user": _w("Asked", "you", "you"),
    "ask_eda_cut": _w("Asked", "for a cut", "cuts"),
    "ask_to_read_the_account": _w("Asked", "to read your account", "times"),
    "save_gene_set": _w("Saved", "a gene set", "gene sets"),
    "export_gene_set": _w("Exported", "a gene set", "gene sets"),
    "build_control_set": _w("Built", "a control set", "control sets"),
    "use_control_set": _w("Used", "a control set", "control sets"),
    "compare_variants_scored": _w("Compared", "scored variants", "variant sets"),
    "optimize_search_parameters": _w("Tuned", "a search", "searches"),
    "separate_controls": _w("Separated", "the controls", "control sets"),
    "adopt_separating_strategy": _w("Adopted", "a separating strategy", "strategies"),
    "remember": _w("Kept", "a note", "notes"),
    "start_gene_model_audit": _w("Started", "an audit", "audits"),
    "review_audit_run": _AUDIT,
    "record_gene_model_verdicts": _w("Recorded", "verdicts", "verdict sets"),
}

__all__ = ["TOOL_WORDS"]
