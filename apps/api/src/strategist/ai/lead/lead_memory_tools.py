"""The Lead's memory tools: recall, save, and forget across conversations."""

from __future__ import annotations

from assistant_core.graph.emit import emit_chunk
from assistant_core.graph.tool_summary import with_summary
from assistant_core.memory.deadline import MemoryStoreTimeoutError
from assistant_core.platform.pydantic_base import CamelModel
from langgraph.config import get_stream_writer
from pydantic import ConfigDict
from pydantic_ai import RunContext
from pydantic_ai.messages import ToolReturn

from strategist.ai.graph.stream_events import (
    memory_saved_event,
    recalled_memories_event,
)
from strategist.ai.lead.deps import LeadDeps
from strategist.ai.lead.dispatch_context import inner_context
from strategist.ai.tools.standalone import memory_tools
from strategist.ai.tools.standalone.memory_tools import KIND_LABELS
from strategist.domain.memory import MemoryKind
from strategist.domain.strategy.step_subtree import serialize_step_subtree

_MEMORY_OFF = (
    "Cross-thread memory is turned off on this account. Let the researcher know "
    "they can turn it on in Settings > Memory."
)


async def search_memory(
    ctx: RunContext[LeadDeps],
    query: str,
    kind: MemoryKind | None = None,
    top_k: int = 5,
) -> ToolReturn[list[dict[str, object]]]:
    """Recall memories from this user's other conversations. Read-only.

    The turn briefing names how many memories of each kind exist on this site
    outside the current conversation. Call this before guessing searches or
    parameters when prior work, domain knowledge, or past strategies/cases could
    help, or when the researcher refers to earlier conversations.

    Args:
        query: What you are looking for (topic, gene family, dataset, or goal).
        kind: Optional kind to search (``case``, ``strategy``, ``knowledge``,
            ``gene_set_note``, or ``preference``). ``case`` holds verified
            goal-to-search recipes and parameter fixes; ``knowledge`` holds
            domain facts the researcher taught Strategist.
        top_k: Maximum memories to return, reranked globally by relevance.
    """
    if ctx.deps.runtime.memory_store is None:
        return with_summary(
            [],
            action="Searched memories",
            result="Memory is turned off",
            ctx=ctx,
            status="warn",
        )
    try:
        recalled = await memory_tools.recall(
            inner_context(ctx),
            query,
            kind,
            top_k,
            exclude_conversation_id=ctx.deps.state.conversation_id,
        )
    except MemoryStoreTimeoutError:
        return with_summary(
            [],
            action="Searched memories",
            result="Timed out",
            ctx=ctx,
            status="warn",
        )
    fresh = ctx.deps.state.domain.memories_to_show(recalled)
    if fresh:
        emit_chunk(get_stream_writer(), recalled_memories_event(memories=fresh))
    return memory_tools.recalled_return(ctx, recalled)


class _StrategyStepRef(CamelModel):
    model_config = ConfigDict(extra="ignore")

    step_id: str | None = None


def _resolve_strategy_content(
    ctx: RunContext[LeadDeps],
    kind: MemoryKind,
    content: dict[str, object],
) -> tuple[dict[str, object], str | None]:
    saved = dict(content)
    ref_step_id = _StrategyStepRef.model_validate(saved).step_id
    target_step_id = (
        ref_step_id
        if ref_step_id is not None
        else (ctx.deps.state.focused_step_id if kind == "strategy" else None)
    )
    if target_step_id is None:
        return saved, None
    graph = ctx.deps.strategy_session.get_graph(None)
    if graph is None or target_step_id not in graph.steps:
        if ref_step_id is not None:
            return saved, target_step_id
        return saved, None
    saved["subtree"] = serialize_step_subtree(graph, target_step_id)
    return saved, None


async def remember(
    ctx: RunContext[LeadDeps],
    kind: MemoryKind,
    name: str,
    summary: str,
    content: dict[str, object],
    tags: list[str] | None = None,
) -> ToolReturn[str]:
    """Save or update one memory for the researcher's future conversations.

    Saves immediately without blocking on an approval prompt and shows an inline
    confirmation with one-click Undo. Use this when the researcher asks you to
    remember something or states a durable preference or biological fact about
    their work. Storing a preference is the complete answer when that is all they
    asked: do not build a strategy just to "validate" a preference.

    ``preference`` entries are keyed by ``name``: when updating an existing
    preference, reuse its exact ``name`` so it replaces instead of duplicating.
    ``gene_set_note`` records a note about an existing set and creates no set.
    For ``strategy``, include ``step_id`` in ``content`` (or save while a step is
    focused) to attach the structured search/parameter and combine subtree for
    that step or substrategy.

    Args:
        kind: Memory kind: ``preference`` (standing instruction pinned on every
            turn), ``knowledge`` (durable biology/project fact), ``case``
            (verified strategy recipe worth keeping), ``strategy``, or
            ``gene_set_note``.
        name: Short, recall-friendly title (e.g. ``Default organism``).
        summary: One concise sentence shown on the saved chip and in Settings.
        content: Structured facts, identifiers, or parameter values a later turn
            can act on directly. Pass ``{"step_id": "<step_id>"}`` with
            ``kind="strategy"`` to attach that step or substrategy subtree.
        tags: Retrieval tags such as organism, assay, or stage (max 8). The site
            ID is recorded separately, so do not repeat it as a tag.
    """
    if ctx.deps.runtime.memory_store is None:
        return with_summary(
            _MEMORY_OFF,
            action="Saved to memory",
            result="Memory is turned off",
            ctx=ctx,
            status="warn",
        )
    saved_content, missing_step_id = _resolve_strategy_content(ctx, kind, content)
    if missing_step_id is not None:
        return with_summary(
            f"Step {missing_step_id!r} is not in the current strategy.",
            action="Saved to memory",
            result="Step not found",
            ctx=ctx,
            status="warn",
        )
    try:
        written = await memory_tools.store_memory(
            inner_context(ctx),
            kind=kind,
            name=name,
            summary=summary,
            content=saved_content,
            tags=tags,
            source_conversation_id=ctx.deps.state.conversation_id,
        )
    except MemoryStoreTimeoutError:
        return with_summary(
            "The memory store timed out. Continue without updating memory and let "
            "the researcher know if they asked to save something.",
            action="Saved to memory",
            result="Timed out",
            ctx=ctx,
            status="warn",
        )
    if written is None:
        return with_summary(
            _MEMORY_OFF,
            action="Saved to memory",
            result="Memory is turned off",
            ctx=ctx,
            status="warn",
        )
    shown_tag = f"{kind}:{written.key}"
    if shown_tag not in ctx.deps.state.domain.shown_memories:
        ctx.deps.state.domain.shown_memories.append(shown_tag)
    emit_chunk(
        get_stream_writer(),
        memory_saved_event(
            key=written.key,
            kind=kind,
            name=name,
            summary=summary,
            action="updated" if written.replaced else "saved",
            site_id=ctx.deps.site_id,
        ),
    )
    verb = "Updated" if written.replaced else "Saved"
    action = "Updated memory" if written.replaced else "Saved to memory"
    return with_summary(
        f"{verb} {written.name} as {KIND_LABELS[written.kind]} under {written.key}",
        action=action,
        result=f"{KIND_LABELS[written.kind]}: {written.name}",
        ctx=ctx,
    )


async def forget_memory(
    ctx: RunContext[LeadDeps],
    name_or_key: str,
    kind: MemoryKind | None = None,
) -> ToolReturn[str]:
    """Delete a saved memory when the researcher asks you to forget it.

    Args:
        name_or_key: Exact name or storage key of the memory to remove.
        kind: Optional kind to disambiguate when two kinds share a name.
    """
    if ctx.deps.runtime.memory_store is None:
        return with_summary(
            _MEMORY_OFF,
            action="Removed from memory",
            result="Memory is turned off",
            ctx=ctx,
            status="warn",
        )
    try:
        outcome = await memory_tools.forget_stored_memory(
            inner_context(ctx),
            name_or_key=name_or_key,
            kind=kind,
        )
    except MemoryStoreTimeoutError:
        return with_summary(
            "The memory store timed out. Continue without updating memory and let "
            "the researcher know if they asked to forget something.",
            action="Removed from memory",
            result="Timed out",
            ctx=ctx,
            status="warn",
        )
    if outcome is None:
        return with_summary(
            _MEMORY_OFF,
            action="Removed from memory",
            result="Memory is turned off",
            ctx=ctx,
            status="warn",
        )
    if outcome.deleted is not None and outcome.kind is not None:
        emit_chunk(
            get_stream_writer(),
            memory_saved_event(
                key=outcome.deleted.key,
                kind=outcome.kind,
                name=outcome.deleted.value.name,
                summary=outcome.deleted.value.summary,
                action="forgotten",
                site_id=outcome.deleted.value.site_id,
            ),
        )
    return with_summary(
        outcome.message,
        action="Removed from memory",
        result=outcome.result,
        ctx=ctx,
        status=outcome.status,
    )


__all__ = ["forget_memory", "remember", "search_memory"]
