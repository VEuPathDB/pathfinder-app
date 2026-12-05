from __future__ import annotations

from typing import Final

from strategist.ai.agents.tool_effect import (
    AUDIT_READ,
    ToolDeclaration,
    ToolEffect,
    audited,
    words,
)

AUDIT_READ_TOOLS: Final[dict[str, ToolDeclaration]] = {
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
        words=words(
            "Checked",
            "a genome",
            "genome",
            "genomes",
            by=("organism",),
            doing="Checking",
            base="Check",
            named_by="organism",
        ),
    ),
    "audit_intron_support": ToolDeclaration(
        effect=ToolEffect.READS, words=audited("gene")
    ),
    "audit_pseudogene_anatomy": ToolDeclaration(
        effect=ToolEffect.READS, words=audited("strain_gene", "reference_gene")
    ),
    "audit_pseudogene_call": ToolDeclaration(
        effect=ToolEffect.READS, words=audited("strain_gene", "reference_gene")
    ),
    "audit_selenoprotein_end": ToolDeclaration(
        effect=ToolEffect.READS, words=audited("gene", "reference_gene")
    ),
    "audit_strain_model": ToolDeclaration(
        effect=ToolEffect.READS, words=audited("strain_gene", "reference_gene")
    ),
    "rate_with_interval": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Rated",
            "a finding",
            "finding",
            "findings",
            by=("checked", "confirmed", "unresolved"),
            doing="Rating",
            base="Rate",
        ),
    ),
    "list_audit_runs": ToolDeclaration(
        effect=ToolEffect.WATCHES,
        words=words(
            "Listed",
            "your audits",
            "audit list",
            "audit lists",
            by=(),
            doing="Listing",
            base="List",
        ),
    ),
    "read_audit_run": ToolDeclaration(effect=ToolEffect.WATCHES, words=AUDIT_READ),
    "list_audit_findings": ToolDeclaration(
        effect=ToolEffect.WATCHES,
        words=words(
            "Read the findings of",
            "an audit",
            "audit",
            "audits",
            by=("run_id",),
            doing="Reading the findings of",
            base="Read the findings of",
        ),
    ),
    "read_audit_findings": ToolDeclaration(
        effect=ToolEffect.WATCHES,
        words=words(
            "Read the findings of",
            "an audit",
            "audit",
            "audits",
            by=("run_id",),
            doing="Reading the findings of",
            base="Read the findings of",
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
            doing="Planning",
            base="Plan",
        ),
    ),
}

__all__ = ["AUDIT_READ_TOOLS"]
