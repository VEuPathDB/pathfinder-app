from __future__ import annotations

from typing import Final

from strategist.ai.agents.tool_effect import (
    AUDIT_READ,
    ToolDeclaration,
    ToolEffect,
    audited,
    words,
)

READ_TOOLS: Final[dict[str, ToolDeclaration]] = {
    "get_record_types": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Read", "the record types", "record type list", "record type lists", by=()
        ),
    ),
    "search_for_searches": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Looked up",
            "searches",
            "search",
            "searches",
            by=("record_type", "query", "keywords", "category"),
        ),
    ),
    "list_transforms": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Read", "the transforms", "transform list", "transform lists", by=()
        ),
    ),
    "read_experiment": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Read", "an experiment", "experiment", "experiments", by=("dataset_id",)
        ),
    ),
    "get_search_overview": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Read", "a search", "search", "searches", by=("record_type", "search_name")
        ),
    ),
    "get_parameter_options": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Read the parameters of",
            "a search",
            "search",
            "searches",
            by=("record_type", "search_name"),
        ),
    ),
    "lookup_phyletic_codes": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Looked up species codes for", "a query", "query", "queries", by=("query",)
        ),
    ),
    "write_phyletic_expression": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Wrote",
            "a species pattern",
            "species pattern",
            "species patterns",
            by=("pattern",),
        ),
    ),
    "check_strategy": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words("Checked", "the strategy", "strategy", "strategies", by=()),
    ),
    "lookup_gene_records": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Looked up genes for",
            "a query",
            "query",
            "queries",
            by=("query", "organism"),
        ),
    ),
    "read_gene_record": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Read",
            "a gene record",
            "gene record",
            "gene records",
            by=("gene_id", "ortholog_organism"),
        ),
    ),
    "get_ai_expression_summary": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Read the expression summary of", "a gene", "gene", "genes", by=("gene_id",)
        ),
    ),
    "list_record_columns": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Read the columns of",
            "a record type",
            "record type",
            "record types",
            by=("record_type", "site_id"),
        ),
    ),
    "read_search_table": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Read",
            "a search table",
            "search table",
            "search tables",
            by=("site_id", "request"),
        ),
    ),
    "search_eda_studies": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Looked up studies for", "a query", "query", "queries", by=("query",)
        ),
    ),
    "describe_eda_study": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Read", "a study", "study", "studies", by=("dataset_id", "entity_id")
        ),
    ),
    "preview_eda_subset": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Previewed",
            "a sample set",
            "sample set",
            "sample sets",
            by=("entity_id", "distribution_variable_id"),
        ),
    ),
    "read_eda_statistics": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Read",
            "a study statistic",
            "study statistic",
            "study statistics",
            by=(
                "kind",
                "output_entity_id",
                "x_variable",
                "y_variable",
                "x_reference_value",
                "y_reference_value",
                "color_by_variable",
            ),
        ),
    ),
    "get_strategy": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words("Read", "the strategy", "strategy", "strategies", by=()),
    ),
    "get_download_url": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Read",
            "a download link",
            "download link",
            "download links",
            by=("wdk_step_id", "attributes", "output_format"),
        ),
    ),
    "read_step_ids": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Read the genes of", "a step", "step", "steps", by=("wdk_step_id",)
        ),
    ),
    "list_gene_sets": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Listed", "your gene sets", "gene set list", "gene set lists", by=()
        ),
    ),
    "read_gene_set": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words("Read", "a gene set", "gene set", "gene sets", by=("gene_set_id",)),
    ),
    "read_gene_ids_from_gene_set": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Read the genes of",
            "a gene set",
            "gene set",
            "gene sets",
            by=("gene_set_id",),
        ),
    ),
    "read_gene_ids_from_strategy": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Read the genes of",
            "a strategy",
            "strategy",
            "strategies",
            by=("strategy_id",),
        ),
    ),
    "list_my_threads": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Listed",
            "your conversations",
            "conversation list",
            "conversation lists",
            by=(),
        ),
    ),
    "read_my_strategies": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Read your strategies on", "a site", "site", "sites", by=("site_id",)
        ),
    ),
    "read_my_thread": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Read",
            "a conversation",
            "conversation",
            "conversations",
            by=("conversation_id",),
        ),
    ),
    "research_web_search": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words("Ran", "a web search", "web search", "web searches", by=("query",)),
    ),
    "research_literature_search": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Ran",
            "a literature search",
            "literature search",
            "literature searches",
            by=("query",),
        ),
    ),
    "search_memory": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Ran", "a note search", "note search", "note searches", by=("query", "kind")
        ),
    ),
    "get_live_strategy_state": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words("Read", "the strategy", "strategy", "strategies", by=()),
    ),
    "list_control_sets": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Listed", "the control sets", "control set list", "control set lists", by=()
        ),
    ),
    "read_control_set": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Read",
            "a control set",
            "control set",
            "control sets",
            by=("control_set_id",),
        ),
    ),
    "compare_search_variants": ToolDeclaration(
        effect=ToolEffect.SEARCHES,
        words=words(
            "Compared",
            "search variants",
            "set of search variants",
            "sets of search variants",
        ),
    ),
    "count_search": ToolDeclaration(
        effect=ToolEffect.SEARCHES,
        words=words("Counted", "a search", "search", "searches"),
    ),
    "propose_readings": ToolDeclaration(
        effect=ToolEffect.SEARCHES,
        words=words("Counted", "plans", "set of plans", "sets of plans"),
    ),
    "count_by_column": ToolDeclaration(
        effect=ToolEffect.SEARCHES,
        words=words(
            "Counted", "a search by column", "search by column", "searches by column"
        ),
    ),
    "count_step_by_column": ToolDeclaration(
        effect=ToolEffect.SEARCHES,
        words=words("Counted", "a step by column", "step by column", "steps by column"),
    ),
    "step_columns": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Read the columns of", "a step", "step", "steps", by=("wdk_step_id",)
        ),
    ),
    "genes_in_search": ToolDeclaration(
        effect=ToolEffect.SEARCHES,
        words=words("Read the genes of", "a search", "search", "searches"),
    ),
    "run_control_tests_on_step": ToolDeclaration(
        effect=ToolEffect.SEARCHES,
        words=words(
            "Tested", "a step on controls", "step on controls", "steps on controls"
        ),
    ),
    "audit_gene_evidence": ToolDeclaration(
        effect=ToolEffect.READS, words=audited("gene")
    ),
    "audit_gene_length": ToolDeclaration(
        effect=ToolEffect.READS, words=audited("gene")
    ),
    "audit_gene_split": ToolDeclaration(
        effect=ToolEffect.READS, words=audited("gene_a", "gene_b")
    ),
    "audit_genome_provenance": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words("Checked", "a genome", "genome", "genomes", by=("organism",)),
    ),
    "audit_intron_support": ToolDeclaration(
        effect=ToolEffect.READS, words=audited("gene")
    ),
    "audit_pseudogene_anatomy": ToolDeclaration(
        effect=ToolEffect.READS, words=audited("reference_gene", "strain_gene")
    ),
    "audit_pseudogene_call": ToolDeclaration(
        effect=ToolEffect.READS, words=audited("reference_gene", "strain_gene")
    ),
    "audit_selenoprotein_end": ToolDeclaration(
        effect=ToolEffect.READS, words=audited("gene", "reference_gene")
    ),
    "audit_strain_model": ToolDeclaration(
        effect=ToolEffect.READS, words=audited("reference_gene", "strain_gene")
    ),
    "rate_with_interval": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Rated",
            "a finding",
            "finding",
            "findings",
            by=("checked", "confirmed", "unresolved"),
        ),
    ),
    "list_audit_runs": ToolDeclaration(
        effect=ToolEffect.WATCHES,
        words=words("Listed", "your audits", "audit list", "audit lists", by=()),
    ),
    "read_audit_run": ToolDeclaration(effect=ToolEffect.WATCHES, words=AUDIT_READ),
    "list_audit_findings": ToolDeclaration(
        effect=ToolEffect.WATCHES,
        words=words(
            "Read the findings of", "an audit", "audit", "audits", by=("run_id",)
        ),
    ),
    "read_audit_findings": ToolDeclaration(
        effect=ToolEffect.WATCHES,
        words=words(
            "Read the findings of", "an audit", "audit", "audits", by=("run_id",)
        ),
    ),
    "plan_gene_model_audit": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Planned",
            "an audit",
            "audit",
            "audits",
            by=("genomes", "targets", "checks", "confirmLimit"),
        ),
    ),
}

__all__ = ["READ_TOOLS"]
