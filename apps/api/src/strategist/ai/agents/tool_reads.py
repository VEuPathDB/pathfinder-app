from __future__ import annotations

from typing import Final

from strategist.ai.agents.tool_effect import (
    ToolDeclaration,
    ToolEffect,
)
from strategist.domain.work_lines import ToolWords

READ_TOOLS: Final[dict[str, ToolDeclaration]] = {
    "get_record_types": ToolDeclaration(
        effect=ToolEffect.READS,
        words=ToolWords(
            verb="Read",
            one="the record types",
            doing="Reading",
            base="Read",
        ),
    ),
    "search_for_searches": ToolDeclaration(
        effect=ToolEffect.READS,
        words=ToolWords(
            verb="Ran",
            one="a search lookup",
            doing="Running",
            base="Run",
            named_by="query",
        ),
    ),
    "list_transforms": ToolDeclaration(
        effect=ToolEffect.READS,
        words=ToolWords(
            verb="Read",
            one="the transform searches",
            doing="Reading",
            base="Read",
        ),
    ),
    "read_experiment": ToolDeclaration(
        effect=ToolEffect.READS,
        words=ToolWords(
            verb="Read",
            one="an experiment",
            doing="Reading",
            base="Read",
        ),
    ),
    "get_search_overview": ToolDeclaration(
        effect=ToolEffect.READS,
        reference=True,
        words=ToolWords(
            verb="Read the details of",
            one="a search",
            doing="Reading the details of",
            base="Read the details of",
        ),
    ),
    "get_parameter_options": ToolDeclaration(
        effect=ToolEffect.READS,
        reference=True,
        words=ToolWords(
            verb="Read the parameters of",
            one="a search",
            doing="Reading the parameters of",
            base="Read the parameters of",
        ),
    ),
    "lookup_phyletic_codes": ToolDeclaration(
        effect=ToolEffect.READS,
        words=ToolWords(
            verb="Looked up species codes for",
            one="a taxon",
            doing="Looking up species codes for",
            base="Look up species codes for",
            named_by="query",
        ),
    ),
    "write_phyletic_expression": ToolDeclaration(
        effect=ToolEffect.READS,
        words=ToolWords(
            verb="Wrote",
            one="a species pattern",
            doing="Writing",
            base="Write",
        ),
    ),
    "check_strategy": ToolDeclaration(
        effect=ToolEffect.READS,
        words=ToolWords(
            verb="Checked",
            one="the strategy",
            doing="Checking",
            base="Check",
        ),
    ),
    "inspect_draft": ToolDeclaration(
        effect=ToolEffect.READS,
        words=ToolWords(
            verb="Inspected",
            one="a draft",
            doing="Inspecting",
            base="Inspect",
        ),
    ),
    "lookup_gene_records": ToolDeclaration(
        effect=ToolEffect.READS,
        words=ToolWords(
            verb="Looked up genes for",
            one="a query",
            doing="Looking up genes for",
            base="Look up genes for",
            named_by="query",
        ),
    ),
    "read_gene_record": ToolDeclaration(
        effect=ToolEffect.READS,
        words=ToolWords(
            verb="Read",
            one="a gene record",
            doing="Reading",
            base="Read",
            named_by="gene_id",
        ),
    ),
    "get_ai_expression_summary": ToolDeclaration(
        effect=ToolEffect.READS,
        words=ToolWords(
            verb="Read the expression summary of",
            one="a gene",
            doing="Reading the expression summary of",
            base="Read the expression summary of",
            named_by="gene_id",
        ),
    ),
    "list_record_columns": ToolDeclaration(
        effect=ToolEffect.READS,
        reference=True,
        words=ToolWords(
            verb="Read the columns of",
            one="a record type",
            doing="Reading the columns of",
            base="Read the columns of",
        ),
    ),
    "read_result_table": ToolDeclaration(
        effect=ToolEffect.READS,
        words=ToolWords(
            verb="Read",
            one="a result table",
            doing="Reading",
            base="Read",
        ),
    ),
    "read_search_table": ToolDeclaration(
        effect=ToolEffect.READS,
        words=ToolWords(
            verb="Read",
            one="a search table",
            doing="Reading",
            base="Read",
        ),
    ),
    "search_eda_studies": ToolDeclaration(
        effect=ToolEffect.READS,
        words=ToolWords(
            verb="Looked up studies for",
            one="a query",
            doing="Looking up studies for",
            base="Look up studies for",
            named_by="query",
        ),
    ),
    "describe_eda_study": ToolDeclaration(
        effect=ToolEffect.READS,
        words=ToolWords(
            verb="Read",
            one="a study",
            doing="Reading",
            base="Read",
        ),
    ),
    "preview_eda_subset": ToolDeclaration(
        effect=ToolEffect.READS,
        words=ToolWords(
            verb="Previewed",
            one="a sample set",
            doing="Previewing",
            base="Preview",
        ),
    ),
    "read_eda_statistics": ToolDeclaration(
        effect=ToolEffect.READS,
        words=ToolWords(
            verb="Read",
            one="a study statistic",
            doing="Reading",
            base="Read",
        ),
    ),
    "research_web_search": ToolDeclaration(
        effect=ToolEffect.READS,
        words=ToolWords(
            verb="Ran",
            one="a web search",
            doing="Running",
            base="Run",
            named_by="query",
        ),
    ),
    "research_literature_search": ToolDeclaration(
        effect=ToolEffect.READS,
        words=ToolWords(
            verb="Ran",
            one="a literature search",
            doing="Running",
            base="Run",
            named_by="query",
        ),
    ),
}

__all__ = ["READ_TOOLS"]
