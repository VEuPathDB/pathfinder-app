"""The read-only tool that answers which genes a built step holds."""

from __future__ import annotations

from typing import Annotated, Protocol

from assistant_core.graph.stream_events import ToolSummaryStatus
from assistant_core.graph.tool_summary import count_noun, with_summary
from assistant_core.platform.pydantic_base import CamelModel
from pydantic import Field
from pydantic_ai import RunContext
from pydantic_ai.messages import ToolReturn

from strategist.ai.capabilities.site_reads import read_in_time
from strategist.ai.graph.turn_records import TurnMarkers
from strategist.ai.tools.standalone._result_models import MAX_SAMPLE_LIMIT
from strategist.ai.tools.standalone._sample_page import sample_page
from strategist.ai.tools.standalone._step_read import held_wdk_step, read_as
from strategist.ai.tools.standalone.results import (
    READ_DEADLINE_SECONDS,
    named_or_root,
    step_sample_seed,
)
from strategist.domain.membership_facts import MembershipFact, judged_genes
from strategist.domain.record_page import ListedRecord
from strategist.domain.root_genes import STEP_IDS_CAP
from strategist.domain.strategy.session import StrategySession
from strategist.services.gene_sets.step_genes import StepIds, first_step_gene_ids
from strategist.services.record_pages import record_page_url

# A whole listing reads up to five pages of a thousand ids each.
LISTING_DEADLINE_SECONDS = 60.0


class StepIdsReader(Protocol):
    """What a step read needs of its caller: the site, the thread's strategy and
    the turn's reads."""

    @property
    def site_id(self) -> str: ...

    @property
    def strategy_session(self) -> StrategySession: ...

    @property
    def turn_markers(self) -> TurnMarkers: ...


class StepMembership(CamelModel):
    wdk_step_id: int
    total: int
    held: list[str]
    not_held: list[str]
    unread: list[str]


class StepGeneIds(CamelModel):
    """The first gene ids of a built step, and how many genes the step holds."""

    wdk_step_id: int
    gene_ids: list[str]
    total: int
    complete: bool


async def _sampled_ids(deps: StepIdsReader, wdk_step_id: int, limit: int) -> StepIds:
    """The ids of the step's first sampled page at the limit, in report order."""
    session = deps.strategy_session
    record_type, _own = await read_as(session, wdk_step_id)
    sampled = await sample_page(
        deps.site_id,
        wdk_step_id,
        limit=limit,
        attributes=["primary_key"],
        record_type=record_type,
        seed=step_sample_seed(session, wdk_step_id),
    )
    return StepIds(gene_ids=sampled.gene_ids, total=sampled.result.total_count)


async def _checked_genes(
    ctx: RunContext[StepIdsReader], wdk_step_id: int, asked: list[str]
) -> tuple[StepMembership, str, str, ToolSummaryStatus]:
    deps = ctx.deps
    step = held_wdk_step(deps.strategy_session, wdk_step_id)
    record_type, _own = await read_as(deps.strategy_session, wdk_step_id)
    read = await read_in_time(
        "read_records",
        f"step {wdk_step_id}",
        lambda: first_step_gene_ids(deps.site_id, wdk_step_id, limit=STEP_IDS_CAP),
        budget_seconds=LISTING_DEADLINE_SECONDS,
    )
    judged = judged_genes(asked, read.gene_ids, read.total)
    named = list(dict.fromkeys(asked))
    deps.turn_markers.record_membership(
        MembershipFact(
            search_label=step.display_label,
            records=[
                ListedRecord(
                    record_id=g, url=record_page_url(deps.site_id, record_type, g)
                )
                for g in named
            ],
            held=judged.held,
            unread=judged.unread,
        )
    )
    return (
        StepMembership(
            wdk_step_id=wdk_step_id,
            total=read.total,
            held=judged.held,
            not_held=judged.not_held,
            unread=judged.unread,
        ),
        "Checked which genes a step holds",
        f"{len(judged.held)} of {count_noun(len(named), 'gene')} held",
        "ok",
    )


async def read_step_ids_summary(
    ctx: RunContext[StepIdsReader],
    wdk_step_id: int | None = None,
    limit: Annotated[int | None, Field(ge=1, le=MAX_SAMPLE_LIMIT)] = None,
    gene_ids: list[str] | None = None,
) -> tuple[StepGeneIds | StepMembership, str, str, ToolSummaryStatus]:
    session = ctx.deps.strategy_session
    wdk_step_id = named_or_root(session.sync_state, wdk_step_id)
    held_wdk_step(session, wdk_step_id)
    if gene_ids:
        return await _checked_genes(ctx, wdk_step_id, gene_ids)
    subject = f"step {wdk_step_id}"
    if limit is None:
        read = await read_in_time(
            "read_records",
            subject,
            lambda: first_step_gene_ids(
                ctx.deps.site_id, wdk_step_id, limit=STEP_IDS_CAP
            ),
            budget_seconds=LISTING_DEADLINE_SECONDS,
        )
    else:
        read = await read_in_time(
            "read_records",
            subject,
            lambda: _sampled_ids(ctx.deps, wdk_step_id, limit),
            budget_seconds=READ_DEADLINE_SECONDS,
        )
    complete = len(read.gene_ids) >= read.total
    ctx.deps.turn_markers.record_listed_genes(wdk_step_id, read.gene_ids)
    status: ToolSummaryStatus = "ok" if read.gene_ids else "empty"
    return (
        StepGeneIds(
            wdk_step_id=wdk_step_id,
            gene_ids=read.gene_ids,
            total=read.total,
            complete=complete,
        ),
        "Read the gene ids of a step",
        f"{len(read.gene_ids):,} of {count_noun(read.total, 'gene')}",
        status,
    )


async def read_step_ids(
    ctx: RunContext[StepIdsReader],
    wdk_step_id: int | None = None,
    limit: Annotated[int | None, Field(ge=1, le=MAX_SAMPLE_LIMIT)] = None,
    gene_ids: list[str] | None = None,
) -> ToolReturn[StepGeneIds | StepMembership]:
    """Return the gene ids a built step of this strategy holds. Read-only.

    This answers "which genes are in step X". With ``gene_ids`` it answers
    "is gene G in the result": only which of those genes the step holds
    comes back. It saves nothing; ``save_gene_set`` is a save the user asked for.

    Args:
        wdk_step_id: The WDK step id of a built step of this strategy. Leave
            it out for the root, which holds the result the researcher sees;
            name another step only when the researcher names that step.
        limit: How many ids to read, at most 100. With a limit the ids are
            the genes a record sample reads at the same limit, spread
            over the step; leave it out for the first 5000 in the site's order.
            ``complete`` says whether the ids are every gene the step holds.
        gene_ids: The genes to check. ``held`` and ``notHeld`` keep the asked
            order; ``unread`` holds ids past the first 5000, which the step
            may hold.
    """
    payload, action, result, status = await read_step_ids_summary(
        ctx, wdk_step_id, limit=limit, gene_ids=gene_ids
    )
    return with_summary(payload, action=action, result=result, ctx=ctx, status=status)
