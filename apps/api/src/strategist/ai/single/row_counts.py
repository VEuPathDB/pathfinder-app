from __future__ import annotations

from collections.abc import Sequence

from pydantic_ai import RunContext

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.tools.standalone.search_reads import resolved_search
from strategist.ai.tools.standalone.step_ids import STEP_IDS_CAP
from strategist.domain.follow_ups import FollowUpRow, joined_count
from strategist.domain.strategy.session import StrategyGraph
from strategist.services.evidence.comparisons import run_search_membership
from strategist.services.evidence.step_answers import ids_the_step_lists
from strategist.services.experiment.variant_comparison import VariantInput
from strategist.services.gene_sets.step_genes import StepIds
from strategist.services.strategies.slow_searches import shows_no_count, timed


def _measurable(ctx: RunContext[LeadDeps], row: FollowUpRow) -> bool:
    site_id = ctx.deps.runtime.strategy_session.site_id
    return (
        row.kind == "add_step"
        and row.search_name is not None
        and row.operator is not None
        and not shows_no_count(site_id, row.search_name)
    )


async def _joined(
    ctx: RunContext[LeadDeps], row: FollowUpRow, listed: StepIds, record_type: str
) -> int | None:
    search_name, operator = row.search_name, row.operator
    if search_name is None or operator is None:
        return None
    search = VariantInput(
        label=row.label, search_name=search_name, parameters=row.parameters
    )
    spec = await resolved_search(ctx, search, record_type=record_type)
    site_id = ctx.deps.runtime.strategy_session.site_id
    membership = await timed(
        site_id, search_name, run_search_membership(site_id, spec, listed.gene_ids)
    )
    if membership.unread:
        return None
    return joined_count(
        operator,
        root=listed.total,
        search=membership.gene_count,
        held=len(membership.held),
    )


async def measured_counts(
    ctx: RunContext[LeadDeps], rows: Sequence[FollowUpRow], graph: StrategyGraph | None
) -> list[int | None]:
    session = ctx.deps.runtime.strategy_session
    sync_state = session.sync_state
    root = None if sync_state is None else sync_state.wdk_root_step_id
    record_type = None if graph is None else graph.record_type
    measured = {row.id for row in rows if _measurable(ctx, row)}
    unmeasured: list[int | None] = [None] * len(rows)
    if not measured or root is None or record_type is None:
        return unmeasured
    listed = await ids_the_step_lists(
        session.site_id, root, listed_at_most=STEP_IDS_CAP
    )
    if len(listed.gene_ids) < listed.total:
        return unmeasured
    return [
        await _joined(ctx, row, listed, record_type) if row.id in measured else None
        for row in rows
    ]
