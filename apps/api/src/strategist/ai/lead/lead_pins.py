"""What Explore and the single agent read before they act: the message they
answer, the memories they may recall and the EDA filter sheet the thread holds
open."""

from __future__ import annotations

import json

from pydantic_ai import RunContext

from strategist.ai.agents.pinned_sheets import blocks_within_budget
from strategist.ai.lead.deps import LeadDeps
from strategist.domain.eda_parts import EdaFilterSheetEntry, OpenEdaSheet
from strategist.domain.strategy.step_subtree import describe_focused_steps

__all__ = [
    "pinned_eda_sheet",
    "pinned_focused_step",
    "pinned_memory_index",
    "pinned_user_prompt",
]

_EDA_SHEET_HEADER = (
    "# Open study filter sheet\n"
    "The block below stays here until its subset is applied. Copy entityId, "
    "variableId and filterType from one entry into the filters array of "
    "`set_study_filters`. A string value must be copied from the vocabulary "
    "shown here."
)
_EDA_CUT_NOTE = (
    "the pinned sheet is over budget, so this variable holds no values; ask "
    "preview_study_subset for its distribution to see the values the current "
    "subset holds"
)


def _eda_block(sheet: OpenEdaSheet) -> str:
    entries = [entry.model_dump(by_alias=True, mode="json") for entry in sheet.entries]
    described = (
        [f"Study description: {sheet.study_description}"]
        if sheet.study_description
        else []
    )
    return "\n".join(
        [f"### filter sheet for {sheet.dataset_id}", *described, json.dumps(entries)]
    )


def _eda_block_without_values(sheet: OpenEdaSheet) -> str:
    """The same block with the vocabularies dropped, names and examples kept."""
    return _eda_block(
        sheet.model_copy(update={"entries": _without_values(sheet.entries)})
    )


def _without_values(
    entries: list[EdaFilterSheetEntry],
) -> list[EdaFilterSheetEntry]:
    return [
        entry.model_copy(update={"vocabulary": [], "vocabulary_note": _EDA_CUT_NOTE})
        if entry.vocabulary_total
        else entry
        for entry in entries
    ]


def pinned_eda_sheet(ctx: RunContext[LeadDeps]) -> str | None:
    """The EDA filter sheet the thread has open, with the values it copies from."""
    sheet = ctx.deps.state.domain.open_eda_sheet
    if sheet is None:
        return None
    blocks = blocks_within_budget(
        [sheet], _eda_block, _eda_block_without_values, cut_last=True
    )
    return "\n\n".join([_EDA_SHEET_HEADER, *blocks])


def pinned_memory_index(ctx: RunContext[LeadDeps]) -> str | None:
    if ctx.deps.runtime.memory_store is None:
        return (
            "## Memory\n"
            "Cross-thread memory is turned off for this account. Do not call remember, "
            "forget_memory, or search_memory; if asked to remember something, tell the "
            "researcher they can enable memory in Settings > Memory."
        )
    index = ctx.deps.state.domain.memory_index
    if not index:
        return None
    counts = ", ".join(f"{n} {kind}" for kind, n in index.items())
    return (
        "## What you can recall about this user\n"
        f"Memories from earlier conversations on this site, not read yet: {counts}. "
        "Call search_memory(query, kind) before guessing searches or asking to read "
        "past conversations when prior work or context applies."
    )


def pinned_user_prompt(ctx: RunContext[LeadDeps]) -> str | None:
    prompt = ctx.deps.state.user_prompt
    if not prompt:
        return None
    return f"## User's latest message\n{prompt}"


def pinned_focused_step(ctx: RunContext[LeadDeps]) -> str | None:
    step_ids = ctx.deps.state.focused_step_ids
    if not step_ids:
        return None
    graph = ctx.deps.strategy_session.get_graph(None)
    if graph is None:
        return None
    summary = describe_focused_steps(graph, step_ids)
    if not summary:
        return None
    if len(step_ids) == 1:
        step_id = step_ids[0]
        return (
            "## Focused step or substrategy\n"
            "The researcher selected this step in the strategy view when sending this "
            "message. Treat questions, edits, or save requests as targeting this "
            "step/substrategy unless they clearly name another part of the strategy. "
            "If they ask to save or remember it for future conversations, call "
            f'remember(kind="strategy", ..., content={{"step_id": "{step_id}"}}).'
            f"\n\n{summary}"
        )
    joined_ids = ", ".join(f'"{sid}"' for sid in step_ids)
    return (
        "## Focused steps\n"
        f"The researcher selected {len(step_ids)} steps ({joined_ids}) in the "
        "strategy view when sending this message. Treat questions, comparisons, or "
        "edits as targeting these selected steps unless they clearly name another "
        "part of the strategy."
        f"\n\n{summary}"
    )
