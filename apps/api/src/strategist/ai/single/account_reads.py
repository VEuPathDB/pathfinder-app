from __future__ import annotations

from typing import Literal
from uuid import UUID

from assistant_core.graph.tool_summary import count_noun, with_summary
from assistant_core.platform.pydantic_base import CamelModel
from pydantic_ai import ApprovalRequired, ModelRetry, RunContext
from pydantic_ai.messages import ToolReturn
from veupathdb.wdk import WDKStrategySummary, list_sites

from strategist.ai.lead.deps import LeadDeps
from strategist.services.conversations.thread_reading import (
    ThreadListing,
    ThreadReading,
    other_threads,
    read_thread,
    standing_leave,
)
from strategist.services.evidence.gene_sets import get_gene_set
from strategist.services.strategies.account_strategies import account_strategies
from strategist.services.strategies.strategy_inspect import (
    InspectedStrategy,
    inspect_strategy,
)

_GENES_READ = 500
_STRATEGIES_READ = 50
_NO_LEAVE = (
    "Reading the researcher's strategies, other conversations or gene sets "
    "needs their leave. Call ask_to_read_the_account first, naming what you want to "
    "read and why."
)


class AccountStrategy(CamelModel):
    wdk_strategy_id: int
    name: str
    status: Literal["saved", "unsaved draft"]
    estimated_size: int | None
    record_class_name: str | None
    last_modified: str

    @classmethod
    def of(cls, summary: WDKStrategySummary) -> AccountStrategy:
        return cls(
            wdk_strategy_id=summary.strategy_id,
            name=summary.name,
            status="saved" if summary.is_saved else "unsaved draft",
            estimated_size=summary.estimated_size,
            record_class_name=summary.record_class_name,
            last_modified=summary.last_modified,
        )


class AccountStrategies(CamelModel):
    site_id: str
    total: int
    saved: int
    strategies: list[AccountStrategy]


class GeneSetReading(CamelModel):
    name: str
    site_id: str
    gene_count: int
    gene_ids: list[str]


async def _has_leave(ctx: RunContext[LeadDeps]) -> None:
    state = ctx.deps.state
    if state.turn_markers.account_reads_allowed:
        return
    if await standing_leave(state.conversation_id, state.user_id):
        return
    raise ModelRetry(_NO_LEAVE)


async def ask_to_read_the_account(
    ctx: RunContext[LeadDeps], what: str
) -> ToolReturn[str]:
    """Ask the researcher's leave to read their strategies, their other
    Strategist conversations or the genes of their gene sets.

    A card shows ``what`` and asks; the researcher allows it or not. Ask when the
    researcher asks about them or when reading them would change your answer. An
    allowed ask lets this turn's reads run.

    Args:
        what: What you want to read and why, in the researcher's terms.
    """
    del what
    if not ctx.tool_call_approved:
        raise ApprovalRequired
    ctx.deps.state.turn_markers.account_reads_allowed = True
    return with_summary(
        "The researcher allowed it. Read what you asked for.",
        action="Asked to read your account",
        result="Allowed",
        ctx=ctx,
    )


async def read_my_strategies(
    ctx: RunContext[LeadDeps],
    site_id: str | None = None,
    *,
    wdk_strategy_id: int | None = None,
    import_signature: str | None = None,
) -> ToolReturn[AccountStrategies | InspectedStrategy]:
    """List the researcher's WDK strategies on a site, or inspect one read-only.

    With neither ``wdk_strategy_id`` nor ``import_signature``, lists the newest
    50 strategies on ``site_id`` (needs their leave). With ``wdk_strategy_id``,
    inspects that strategy's steps read-only (needs their leave). With
    ``import_signature`` (from a ``/workspace/strategies/import/<signature>``
    link the researcher shared), inspects its steps read-only without importing
    it or modifying this conversation's strategy.

    Args:
        site_id: The site to read, such as plasmodb or hostdb. Omit it for
            this conversation's site.
        wdk_strategy_id: Optional numeric strategy id to inspect read-only.
        import_signature: Optional WDK share/import signature or URL to inspect
            read-only.
    """
    site = site_id or ctx.deps.site_id
    known = sorted(info.id for info in list_sites())
    if site not in known:
        msg = f"No site is named {site}. Name one of: {', '.join(known)}."
        raise ModelRetry(msg)
    if wdk_strategy_id is not None and import_signature is not None:
        msg = "Pass either wdk_strategy_id or import_signature, not both."
        raise ModelRetry(msg)
    where = "" if site == ctx.deps.site_id else f" on {site}"
    if import_signature is not None:
        inspected = await inspect_strategy(site, import_signature=import_signature)
        return with_summary(
            inspected,
            action=f"Inspected shared strategy{where}",
            result=count_noun(inspected.step_count, "step"),
            ctx=ctx,
        )
    await _has_leave(ctx)
    if wdk_strategy_id is not None:
        inspected = await inspect_strategy(site, wdk_strategy_id=wdk_strategy_id)
        return with_summary(
            inspected,
            action=f"Inspected {inspected.name}{where}",
            result=count_noun(inspected.step_count, "step"),
            ctx=ctx,
        )
    summaries = await account_strategies(site)
    read = AccountStrategies(
        site_id=site,
        total=len(summaries),
        saved=sum(summary.is_saved for summary in summaries),
        strategies=[AccountStrategy.of(s) for s in summaries[:_STRATEGIES_READ]],
    )
    return with_summary(
        read,
        action=f"Read your strategies{where}",
        result=f"{read.total:,} {'strategy' if read.total == 1 else 'strategies'}, {read.saved} saved",
        ctx=ctx,
    )


async def list_my_threads(
    ctx: RunContext[LeadDeps],
) -> ToolReturn[list[ThreadListing]]:
    """The researcher's other Strategist conversations, most recent first. Needs
    their leave."""
    await _has_leave(ctx)
    state = ctx.deps.state
    threads = await other_threads(state.user_id, but=state.conversation_id)
    return with_summary(
        threads,
        action="Listed your conversations",
        result=count_noun(len(threads), "conversation"),
        ctx=ctx,
    )


async def read_my_thread(
    ctx: RunContext[LeadDeps], conversation_id: UUID
) -> ToolReturn[ThreadReading]:
    """The requests and replies of one of the researcher's other conversations,
    the latest 20. Needs their leave."""
    await _has_leave(ctx)
    read = await read_thread(ctx.deps.state.user_id, conversation_id)
    return with_summary(read, action="Read another conversation", ctx=ctx)


async def read_gene_set(
    ctx: RunContext[LeadDeps], gene_set_id: str
) -> ToolReturn[GeneSetReading]:
    """The genes of one of the researcher's gene sets, the first 500. Needs their
    leave. ``list_gene_sets`` names the sets and their ids."""
    await _has_leave(ctx)
    gene_set = await get_gene_set(gene_set_id, user_id=ctx.deps.state.user_id)
    if gene_set is None:
        msg = f"The researcher holds no gene set {gene_set_id}; list_gene_sets names theirs."
        raise ModelRetry(msg)
    read = GeneSetReading(
        name=gene_set.name,
        site_id=gene_set.site_id,
        gene_count=len(gene_set.gene_ids),
        gene_ids=gene_set.gene_ids[:_GENES_READ],
    )
    return with_summary(
        read,
        action="Read a gene set",
        result=count_noun(read.gene_count, "gene"),
        ctx=ctx,
    )


__all__ = [
    "AccountStrategies",
    "AccountStrategy",
    "GeneSetReading",
    "InspectedStrategy",
    "ask_to_read_the_account",
    "list_my_threads",
    "read_gene_set",
    "read_my_strategies",
    "read_my_thread",
]
