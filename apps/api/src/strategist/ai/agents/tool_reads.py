from __future__ import annotations

from typing import Final

from strategist.ai.agents.tool_effect import (
    ToolDeclaration,
    ToolEffect,
    words,
)

READ_TOOLS: Final[dict[str, ToolDeclaration]] = {
    "get_record_types": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Read",
            "the record types",
            "record type list",
            "record type lists",
            by=(),
            doing="Reading",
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
            doing="Looking up",
        ),
    ),
    "list_transforms": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Read",
            "the transforms",
            "transform list",
            "transform lists",
            by=(),
            doing="Reading",
        ),
    ),
    "read_experiment": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Read",
            "an experiment",
            "experiment",
            "experiments",
            by=("dataset_id",),
            doing="Reading",
        ),
    ),
    "get_search_overview": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Read",
            "a search",
            "search",
            "searches",
            by=("record_type", "search_name"),
            doing="Reading",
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
            doing="Reading the parameters of",
        ),
    ),
    "lookup_phyletic_codes": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Looked up species codes for",
            "a query",
            "query",
            "queries",
            by=("query",),
            doing="Looking up species codes for",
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
            doing="Writing",
        ),
    ),
    "check_strategy": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Checked", "the strategy", "strategy", "strategies", by=(), doing="Checking"
        ),
    ),
    "lookup_gene_records": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Looked up genes for",
            "a query",
            "query",
            "queries",
            by=("query", "organism"),
            doing="Looking up genes for",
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
            doing="Reading",
        ),
    ),
    "get_ai_expression_summary": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Read the expression summary of",
            "a gene",
            "gene",
            "genes",
            by=("gene_id",),
            doing="Reading the expression summary of",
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
            doing="Reading the columns of",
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
            doing="Reading",
        ),
    ),
    "search_eda_studies": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Looked up studies for",
            "a query",
            "query",
            "queries",
            by=("query",),
            doing="Looking up studies for",
        ),
    ),
    "describe_eda_study": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Read",
            "a study",
            "study",
            "studies",
            by=("dataset_id", "entity_id"),
            doing="Reading",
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
            doing="Previewing",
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
            doing="Reading",
        ),
    ),
    "get_strategy": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Read", "the strategy", "strategy", "strategies", by=(), doing="Reading"
        ),
    ),
    "get_download_url": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Read",
            "a download link",
            "download link",
            "download links",
            by=("wdk_step_id", "attributes", "output_format"),
            doing="Reading",
        ),
    ),
    "read_step_ids": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Read the genes of",
            "a step",
            "step",
            "steps",
            by=("wdk_step_id",),
            doing="Reading the genes of",
        ),
    ),
    "list_gene_sets": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Listed",
            "your gene sets",
            "gene set list",
            "gene set lists",
            by=(),
            doing="Listing",
        ),
    ),
    "read_gene_set": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Read",
            "a gene set",
            "gene set",
            "gene sets",
            by=("gene_set_id",),
            doing="Reading",
        ),
    ),
    "read_gene_ids_from_gene_set": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Read the genes of",
            "a gene set",
            "gene set",
            "gene sets",
            by=("gene_set_id",),
            doing="Reading the genes of",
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
            doing="Reading the genes of",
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
            doing="Listing",
        ),
    ),
    "read_my_strategies": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Read your strategies on",
            "a site",
            "site",
            "sites",
            by=("site_id",),
            doing="Reading your strategies on",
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
            doing="Reading",
        ),
    ),
    "research_web_search": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Ran",
            "a web search",
            "web search",
            "web searches",
            by=("query",),
            doing="Running",
        ),
    ),
    "research_literature_search": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Ran",
            "a literature search",
            "literature search",
            "literature searches",
            by=("query",),
            doing="Running",
        ),
    ),
    "search_memory": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Ran",
            "a note search",
            "note search",
            "note searches",
            by=("query", "kind"),
            doing="Running",
        ),
    ),
    "get_live_strategy_state": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Read", "the strategy", "strategy", "strategies", by=(), doing="Reading"
        ),
    ),
    "list_control_sets": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Listed",
            "the control sets",
            "control set list",
            "control set lists",
            by=(),
            doing="Listing",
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
            doing="Reading",
        ),
    ),
    "step_columns": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Read the columns of",
            "a step",
            "step",
            "steps",
            by=("wdk_step_id",),
            doing="Reading the columns of",
        ),
    ),
}

__all__ = ["READ_TOOLS"]
