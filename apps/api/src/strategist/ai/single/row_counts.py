from __future__ import annotations

from pydantic_ai import RunContext

from strategist.ai.lead.sub_agent_tools import LeadDeps
from strategist.ai.tools.standalone.search_reads import resolved_search
from strategist.ai.tools.standalone.step_ids import STEP_IDS_CAP
from strategist.domain.follow_ups import FollowUpRow, joined_count
from strategist.domain.strategy.session import StrategyGraph
from strategist.services.evidence.comparisons import run_search_membership
from strategist.services.evidence.step_answers import ids_the_step_lists
from strategist.services.experiment.variant_comparison import VariantInput
from strategist.services.strategies.slow_searches import shows_no_count


def _root_to_join(ctx: RunContext[LeadDeps], row: FollowUpRow) -> int | None:
    session = ctx.deps.runtime.strategy_session
    sync_state = session.sync_state
    root = None if sync_state is None else sync_state.wdk_root_step_id
    if row.kind != "add_step" or row.search_name is None or root is None:
        return None
    return None if shows_no_count(session.site_id, row.search_name) else root


async def measured_count(
    ctx: RunContext[LeadDeps], row: FollowUpRow, graph: StrategyGraph
) -> int | None:
    root = _root_to_join(ctx, row)
    record_type = graph.record_type
    search_name, operator = row.search_name, row.operator
    if root is None or record_type is None or search_name is None or operator is None:
        return None
    site_id = ctx.deps.runtime.strategy_session.site_id
    listed = await ids_the_step_lists(site_id, root, listed_at_most=STEP_IDS_CAP)
    if len(listed.gene_ids) < listed.total:
        return None
    search = VariantInput(
        label=row.label, search_name=search_name, parameters=row.parameters
    )
    spec = await resolved_search(ctx, search, record_type=record_type)
    membership = await run_search_membership(site_id, spec, listed.gene_ids)
    if membership.unread:
        return None
    return joined_count(
        operator,
        root=listed.total,
        search=membership.gene_count,
        held=len(membership.held),
    )
