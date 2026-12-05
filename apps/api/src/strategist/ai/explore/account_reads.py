from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Final, Literal
from uuid import UUID

from assistant_core.graph.tool_summary import count_noun, with_summary
from assistant_core.platform.pydantic_base import CamelModel
from pydantic import BaseModel, ConfigDict
from pydantic_ai import ApprovalRequired, ModelRetry, RunContext
from pydantic_ai.messages import ToolReturn
from pydantic_ai.toolsets.abstract import ToolsetTool
from pydantic_ai.toolsets.wrapper import WrapperToolset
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

ASK_TOOL: Final = "ask_to_read_the_account"
EXPORT_TOOL: Final = "export_result"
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


class _NamesAGeneSet(BaseModel):
    model_config = ConfigDict(extra="ignore")

    gene_set_id: str | None = None


@dataclass
class AccountLeaveToolset(WrapperToolset[LeadDeps]):
    exports: str = EXPORT_TOOL

    @property
    def id(self) -> str | None:
        return None

    async def call_tool(
        self,
        name: str,
        tool_args: dict[str, Any],
        ctx: RunContext[LeadDeps],
        tool: ToolsetTool[LeadDeps],
    ) -> Any:
        named = _NamesAGeneSet.model_validate(tool_args).gene_set_id
        if name == self.exports and named is not None:
            await _has_leave(ctx)
        return await self.wrapped.call_tool(name, tool_args, ctx, tool)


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
    ctx: RunContext[LeadDeps], site_id: str | None = None
) -> ToolReturn[AccountStrategies]:
    """The researcher's WDK strategies on a site, saved ones and unsaved drafts,
    the newest 50 and the totals. Needs their leave.

    Args:
        site_id: The site to read, such as plasmodb or vectorbase. Omit it for
            this conversation's site.
    """
    site = site_id or ctx.deps.site_id
    known = sorted(info.id for info in list_sites())
    if site not in known:
        msg = f"No site is named {site}. Name one of: {', '.join(known)}."
        raise ModelRetry(msg)
    await _has_leave(ctx)
    summaries = await account_strategies(site)
    read = AccountStrategies(
        site_id=site,
        total=len(summaries),
        saved=sum(summary.is_saved for summary in summaries),
        strategies=[AccountStrategy.of(s) for s in summaries[:_STRATEGIES_READ]],
    )
    return with_summary(
        read,
        action=f"Read your strategies on {site}",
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
    "ASK_TOOL",
    "AccountLeaveToolset",
    "AccountStrategies",
    "AccountStrategy",
    "GeneSetReading",
    "ask_to_read_the_account",
    "list_my_threads",
    "read_gene_set",
    "read_my_strategies",
    "read_my_thread",
]
