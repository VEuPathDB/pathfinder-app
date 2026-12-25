from __future__ import annotations

from typing import Final

from strategist.ai.agents.tool_effect import (
    AUDIT_READ,
    ToolDeclaration,
    ToolEffect,
)
from strategist.domain.work_lines import ToolWords

ACTION_TOOLS: Final[dict[str, ToolDeclaration]] = {
    "build_strategy": ToolDeclaration(
        effect=ToolEffect.BUILDS,
        words=ToolWords(
            verb="Built",
            one="the strategy",
            doing="Building",
            base="Build",
        ),
    ),
    "commit_strategy": ToolDeclaration(
        effect=ToolEffect.BUILDS,
        words=ToolWords(
            verb="Saved",
            one="the strategy",
            doing="Saving",
            base="Save",
        ),
    ),
    "commit_gene_list": ToolDeclaration(
        effect=ToolEffect.BUILDS,
        words=ToolWords(
            verb="Saved",
            one="a gene list as a strategy",
            doing="Saving",
            base="Save",
        ),
    ),
    "open_study_analysis": ToolDeclaration(
        effect=ToolEffect.BUILDS,
        words=ToolWords(verb="Opened", one="a study", doing="Opening", base="Open"),
    ),
    "set_study_filters": ToolDeclaration(
        effect=ToolEffect.BUILDS,
        words=ToolWords(
            verb="Filtered",
            one="samples",
            doing="Filtering",
            base="Filter",
        ),
    ),
    "run_study_comparison": ToolDeclaration(
        effect=ToolEffect.BUILDS,
        words=ToolWords(
            verb="Ran",
            one="a comparison",
            doing="Running",
            base="Run",
        ),
    ),
    "run_study_pca": ToolDeclaration(
        effect=ToolEffect.BUILDS,
        words=ToolWords(verb="Ran", one="a PCA", doing="Running", base="Run"),
    ),
    "export_study_subset": ToolDeclaration(
        effect=ToolEffect.BUILDS,
        words=ToolWords(
            verb="Exported",
            one="a study subset step",
            doing="Exporting",
            base="Export",
        ),
    ),
    "export_de_genes": ToolDeclaration(
        effect=ToolEffect.BUILDS,
        words=ToolWords(
            verb="Exported",
            one="a differential-expression step",
            doing="Exporting",
            base="Export",
        ),
    ),
    "update_leaf_params": ToolDeclaration(
        effect=ToolEffect.WRITES,
        words=ToolWords(
            verb="Changed",
            one="a step's values",
            doing="Changing",
            base="Change",
        ),
    ),
    "map_orthologs": ToolDeclaration(
        effect=ToolEffect.WRITES,
        words=ToolWords(
            verb="Mapped",
            one="orthologs",
            doing="Mapping",
            base="Map",
        ),
    ),
    "insert_saved_strategy": ToolDeclaration(
        effect=ToolEffect.WRITES,
        words=ToolWords(
            verb="Inserted",
            one="a saved strategy",
            doing="Inserting",
            base="Insert",
        ),
    ),
    "undo_last_change": ToolDeclaration(
        effect=ToolEffect.WRITES,
        words=ToolWords(
            verb="Undid",
            one="the last change",
            doing="Undoing",
            base="Undo",
        ),
    ),
    "delete_step": ToolDeclaration(
        effect=ToolEffect.WRITES,
        words=ToolWords(verb="Removed", one="a step", doing="Removing", base="Remove"),
    ),
    "clear_strategy": ToolDeclaration(
        effect=ToolEffect.WRITES,
        words=ToolWords(
            verb="Cleared",
            one="the strategy",
            doing="Clearing",
            base="Clear",
        ),
    ),
    "suggest_next_steps": ToolDeclaration(
        effect=ToolEffect.ASKS,
        words=ToolWords(
            verb="Offered",
            one="next steps",
            base="Offer",
        ),
    ),
    "consult_user": ToolDeclaration(
        effect=ToolEffect.ASKS,
        words=ToolWords(verb="Asked", one="you", base="Ask"),
    ),
    "ask_study_cut": ToolDeclaration(
        effect=ToolEffect.ASKS,
        words=ToolWords(verb="Asked", one="for a cut", base="Ask"),
    ),
    "ask_to_read_the_account": ToolDeclaration(
        effect=ToolEffect.ASKS,
        words=ToolWords(verb="Asked", one="to read your account", base="Ask"),
    ),
    "save_gene_set": ToolDeclaration(
        effect=ToolEffect.WRITES,
        words=ToolWords(
            verb="Saved",
            one="a gene set",
            doing="Saving",
            base="Save",
            named_by="name",
        ),
    ),
    "export_result": ToolDeclaration(
        effect=ToolEffect.WRITES,
        words=ToolWords(
            verb="Exported",
            one="a file",
            doing="Exporting",
            base="Export",
        ),
    ),
    "build_control_set": ToolDeclaration(
        effect=ToolEffect.WRITES,
        words=ToolWords(
            verb="Built",
            one="a control set",
            doing="Building",
            base="Build",
            named_by="name",
        ),
    ),
    "use_control_set": ToolDeclaration(
        effect=ToolEffect.WRITES,
        words=ToolWords(
            verb="Used",
            one="a control set",
            doing="Using",
            base="Use",
        ),
    ),
    "compare_variants_scored": ToolDeclaration(
        effect=ToolEffect.WRITES,
        words=ToolWords(
            verb="Compared",
            one="scored variants",
            doing="Comparing",
            base="Compare",
        ),
    ),
    "optimize_search_parameters": ToolDeclaration(
        effect=ToolEffect.WRITES,
        words=ToolWords(verb="Tuned", one="a search", doing="Tuning", base="Tune"),
    ),
    "separate_controls": ToolDeclaration(
        effect=ToolEffect.WRITES,
        words=ToolWords(
            verb="Separated",
            one="the controls",
            doing="Separating",
            base="Separate",
        ),
    ),
    "adopt_separating_strategy": ToolDeclaration(
        effect=ToolEffect.WRITES,
        words=ToolWords(
            verb="Adopted",
            one="a separating strategy",
            doing="Adopting",
            base="Adopt",
        ),
    ),
    "remember": ToolDeclaration(
        effect=ToolEffect.WRITES,
        words=ToolWords(
            verb="Saved",
            one="to memory",
            doing="Saving",
            base="Save",
        ),
    ),
    "forget_memory": ToolDeclaration(
        effect=ToolEffect.WRITES,
        words=ToolWords(
            verb="Removed",
            one="from memory",
            doing="Removing",
            base="Remove",
        ),
    ),
    "start_gene_model_audit": ToolDeclaration(
        effect=ToolEffect.WRITES,
        words=ToolWords(verb="Started", one="an audit", doing="Starting", base="Start"),
    ),
    "review_audit_run": ToolDeclaration(effect=ToolEffect.WRITES, words=AUDIT_READ),
    "record_gene_model_verdicts": ToolDeclaration(
        effect=ToolEffect.WRITES,
        words=ToolWords(
            verb="Recorded",
            one="verdicts",
            doing="Recording",
            base="Record",
        ),
    ),
}

__all__ = ["ACTION_TOOLS"]
