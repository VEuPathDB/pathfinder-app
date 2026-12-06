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
    "open_eda_analysis": ToolDeclaration(
        effect=ToolEffect.BUILDS,
        words=ToolWords(verb="Opened", one="a study", doing="Opening", base="Open"),
    ),
    "set_eda_filters": ToolDeclaration(
        effect=ToolEffect.BUILDS,
        words=ToolWords(
            verb="Filtered",
            one="samples",
            doing="Filtering",
            base="Filter",
        ),
    ),
    "run_eda_compute": ToolDeclaration(
        effect=ToolEffect.BUILDS,
        words=ToolWords(
            verb="Ran",
            one="a comparison",
            doing="Running",
            base="Run",
        ),
    ),
    "run_eda_dimensionality_reduction": ToolDeclaration(
        effect=ToolEffect.BUILDS,
        words=ToolWords(verb="Ran", one="a PCA", doing="Running", base="Run"),
    ),
    "create_eda_step": ToolDeclaration(
        effect=ToolEffect.BUILDS,
        words=ToolWords(
            verb="Added",
            one="a study step",
            doing="Adding",
            base="Add",
        ),
    ),
    "apply_operations": ToolDeclaration(
        effect=ToolEffect.WRITES,
        words=ToolWords(
            verb="Changed",
            one="the strategy",
            doing="Changing",
            base="Change",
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
    "update_combine_operator": ToolDeclaration(
        effect=ToolEffect.WRITES,
        words=ToolWords(
            verb="Changed",
            one="a combine",
            doing="Changing",
            base="Change",
        ),
    ),
    "update_step_metadata": ToolDeclaration(
        effect=ToolEffect.WRITES,
        words=ToolWords(
            verb="Renamed",
            one="a step",
            doing="Renaming",
            base="Rename",
            named_by="display_name",
        ),
    ),
    "add_step_filter": ToolDeclaration(
        effect=ToolEffect.WRITES,
        words=ToolWords(
            verb="Filtered", one="a step", doing="Filtering", base="Filter"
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
    "replace_subtree": ToolDeclaration(
        effect=ToolEffect.WRITES,
        words=ToolWords(
            verb="Replaced",
            one="part of the strategy",
            doing="Replacing",
            base="Replace",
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
    "rename_strategy": ToolDeclaration(
        effect=ToolEffect.WRITES,
        words=ToolWords(
            verb="Renamed",
            one="the strategy",
            doing="Renaming",
            base="Rename",
            named_by="name",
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
    "suggest_questions": ToolDeclaration(
        effect=ToolEffect.ASKS,
        words=ToolWords(
            verb="Offered",
            one="questions",
            base="Offer",
        ),
    ),
    "consult_user": ToolDeclaration(
        effect=ToolEffect.ASKS,
        words=ToolWords(verb="Asked", one="you", base="Ask"),
    ),
    "ask_eda_cut": ToolDeclaration(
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
            verb="Kept",
            one="a note",
            doing="Keeping",
            base="Keep",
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
