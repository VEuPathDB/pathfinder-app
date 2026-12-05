from __future__ import annotations

from typing import Final

from strategist.ai.agents.tool_effect import (
    AUDIT_READ,
    ToolDeclaration,
    ToolEffect,
    words,
)

ACTION_TOOLS: Final[dict[str, ToolDeclaration]] = {
    "build_strategy": ToolDeclaration(
        effect=ToolEffect.BUILDS,
        words=words(
            "Built", "the strategy", "strategy", "strategies", doing="Building"
        ),
    ),
    "open_eda_analysis": ToolDeclaration(
        effect=ToolEffect.BUILDS,
        words=words("Opened", "a study", "study", "studies", doing="Opening"),
    ),
    "set_eda_filters": ToolDeclaration(
        effect=ToolEffect.BUILDS,
        words=words(
            "Filtered", "samples", "sample set", "sample sets", doing="Filtering"
        ),
    ),
    "run_eda_compute": ToolDeclaration(
        effect=ToolEffect.BUILDS,
        words=words(
            "Ran", "a comparison", "comparison", "comparisons", doing="Running"
        ),
    ),
    "run_eda_dimensionality_reduction": ToolDeclaration(
        effect=ToolEffect.BUILDS,
        words=words("Ran", "a PCA", "PCA", "PCAs", doing="Running"),
    ),
    "create_eda_step": ToolDeclaration(
        effect=ToolEffect.BUILDS,
        words=words(
            "Added", "a study step", "study step", "study steps", doing="Adding"
        ),
    ),
    "apply_operations": ToolDeclaration(
        effect=ToolEffect.WRITES,
        words=words("Changed", "the strategy", "change", "changes", doing="Changing"),
    ),
    "update_leaf_params": ToolDeclaration(
        effect=ToolEffect.WRITES,
        words=words("Changed", "a step's values", "step", "steps", doing="Changing"),
    ),
    "update_combine_operator": ToolDeclaration(
        effect=ToolEffect.WRITES,
        words=words("Changed", "a combine", "combine", "combines", doing="Changing"),
    ),
    "update_step_metadata": ToolDeclaration(
        effect=ToolEffect.WRITES,
        words=words("Renamed", "a step", "step", "steps", doing="Renaming"),
    ),
    "add_step_filter": ToolDeclaration(
        effect=ToolEffect.WRITES,
        words=words("Filtered", "a step", "step", "steps", doing="Filtering"),
    ),
    "insert_saved_strategy": ToolDeclaration(
        effect=ToolEffect.WRITES,
        words=words(
            "Inserted",
            "a saved strategy",
            "saved strategy",
            "saved strategies",
            doing="Inserting",
        ),
    ),
    "undo_last_change": ToolDeclaration(
        effect=ToolEffect.WRITES,
        words=words("Undid", "the last change", "change", "changes", doing="Undoing"),
    ),
    "replace_subtree": ToolDeclaration(
        effect=ToolEffect.WRITES,
        words=words(
            "Replaced", "part of the strategy", "part", "parts", doing="Replacing"
        ),
    ),
    "delete_step": ToolDeclaration(
        effect=ToolEffect.WRITES,
        words=words("Removed", "a step", "step", "steps", doing="Removing"),
    ),
    "clear_strategy": ToolDeclaration(
        effect=ToolEffect.WRITES,
        words=words(
            "Cleared", "the strategy", "strategy", "strategies", doing="Clearing"
        ),
    ),
    "rename_strategy": ToolDeclaration(
        effect=ToolEffect.WRITES,
        words=words(
            "Renamed", "the strategy", "strategy", "strategies", doing="Renaming"
        ),
    ),
    "suggest_next_steps": ToolDeclaration(
        effect=ToolEffect.ASKS,
        words=words("Offered", "next steps", "set of next steps", "sets of next steps"),
    ),
    "suggest_questions": ToolDeclaration(
        effect=ToolEffect.ASKS,
        words=words("Offered", "questions", "set of questions", "sets of questions"),
    ),
    "consult_user": ToolDeclaration(
        effect=ToolEffect.ASKS, words=words("Asked", "you", "question", "questions")
    ),
    "ask_eda_cut": ToolDeclaration(
        effect=ToolEffect.ASKS, words=words("Asked", "for a cut", "cut", "cuts")
    ),
    "ask_to_read_the_account": ToolDeclaration(
        effect=ToolEffect.ASKS,
        words=words("Asked", "to read your account", "request", "requests"),
    ),
    "save_gene_set": ToolDeclaration(
        effect=ToolEffect.WRITES,
        words=words("Saved", "a gene set", "gene set", "gene sets", doing="Saving"),
    ),
    "export_gene_set": ToolDeclaration(
        effect=ToolEffect.WRITES,
        words=words(
            "Exported", "a gene set", "gene set", "gene sets", doing="Exporting"
        ),
    ),
    "build_control_set": ToolDeclaration(
        effect=ToolEffect.WRITES,
        words=words(
            "Built", "a control set", "control set", "control sets", doing="Building"
        ),
    ),
    "use_control_set": ToolDeclaration(
        effect=ToolEffect.WRITES,
        words=words(
            "Used", "a control set", "control set", "control sets", doing="Using"
        ),
    ),
    "compare_variants_scored": ToolDeclaration(
        effect=ToolEffect.WRITES,
        words=words(
            "Compared",
            "scored variants",
            "set of scored variants",
            "sets of scored variants",
            doing="Comparing",
        ),
    ),
    "optimize_search_parameters": ToolDeclaration(
        effect=ToolEffect.WRITES,
        words=words("Tuned", "a search", "search", "searches", doing="Tuning"),
    ),
    "separate_controls": ToolDeclaration(
        effect=ToolEffect.WRITES,
        words=words(
            "Separated",
            "the controls",
            "control run",
            "control runs",
            doing="Separating",
        ),
    ),
    "adopt_separating_strategy": ToolDeclaration(
        effect=ToolEffect.WRITES,
        words=words(
            "Adopted",
            "a separating strategy",
            "separating strategy",
            "separating strategies",
            doing="Adopting",
        ),
    ),
    "remember": ToolDeclaration(
        effect=ToolEffect.WRITES,
        words=words("Kept", "a note", "note", "notes", doing="Keeping"),
    ),
    "start_gene_model_audit": ToolDeclaration(
        effect=ToolEffect.WRITES,
        words=words("Started", "an audit", "audit", "audits", doing="Starting"),
    ),
    "review_audit_run": ToolDeclaration(effect=ToolEffect.WRITES, words=AUDIT_READ),
    "record_gene_model_verdicts": ToolDeclaration(
        effect=ToolEffect.WRITES,
        words=words(
            "Recorded",
            "verdicts",
            "set of verdicts",
            "sets of verdicts",
            doing="Recording",
        ),
    ),
}

__all__ = ["ACTION_TOOLS"]
