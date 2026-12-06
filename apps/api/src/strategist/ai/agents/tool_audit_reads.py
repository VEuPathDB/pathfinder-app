from __future__ import annotations

from typing import Final

from strategist.ai.agents.tool_effect import (
    AUDIT_READ,
    ToolDeclaration,
    ToolEffect,
    audited,
)
from strategist.domain.work_lines import ToolWords

AUDIT_READ_TOOLS: Final[dict[str, ToolDeclaration]] = {
    "audit_gene_evidence": ToolDeclaration(
        effect=ToolEffect.READS, words=audited("gene")
    ),
    "audit_gene_length": ToolDeclaration(
        effect=ToolEffect.READS, words=audited("gene")
    ),
    "audit_gene_split": ToolDeclaration(
        effect=ToolEffect.READS, words=audited("gene_a")
    ),
    "audit_genome_provenance": ToolDeclaration(
        effect=ToolEffect.READS,
        words=ToolWords(
            verb="Checked",
            one="a genome",
            doing="Checking",
            base="Check",
            named_by="organism",
        ),
    ),
    "audit_intron_support": ToolDeclaration(
        effect=ToolEffect.READS, words=audited("gene")
    ),
    "audit_pseudogene_anatomy": ToolDeclaration(
        effect=ToolEffect.READS, words=audited("strain_gene")
    ),
    "audit_pseudogene_call": ToolDeclaration(
        effect=ToolEffect.READS, words=audited("strain_gene")
    ),
    "audit_selenoprotein_end": ToolDeclaration(
        effect=ToolEffect.READS, words=audited("gene")
    ),
    "audit_strain_model": ToolDeclaration(
        effect=ToolEffect.READS, words=audited("strain_gene")
    ),
    "rate_with_interval": ToolDeclaration(
        effect=ToolEffect.READS,
        words=ToolWords(
            verb="Rated",
            one="a finding",
            doing="Rating",
            base="Rate",
        ),
    ),
    "list_audit_runs": ToolDeclaration(
        effect=ToolEffect.WATCHES,
        words=ToolWords(
            verb="Listed",
            one="your audits",
            doing="Listing",
            base="List",
        ),
    ),
    "read_audit_run": ToolDeclaration(effect=ToolEffect.WATCHES, words=AUDIT_READ),
    "list_audit_findings": ToolDeclaration(
        effect=ToolEffect.WATCHES,
        words=ToolWords(
            verb="Read the findings of",
            one="an audit",
            doing="Reading the findings of",
            base="Read the findings of",
        ),
    ),
    "read_audit_findings": ToolDeclaration(
        effect=ToolEffect.WATCHES,
        words=ToolWords(
            verb="Read the findings of",
            one="an audit",
            doing="Reading the findings of",
            base="Read the findings of",
        ),
    ),
    "plan_gene_model_audit": ToolDeclaration(
        effect=ToolEffect.READS,
        words=ToolWords(
            verb="Planned",
            one="an audit",
            doing="Planning",
            base="Plan",
        ),
    ),
}

__all__ = ["AUDIT_READ_TOOLS"]
