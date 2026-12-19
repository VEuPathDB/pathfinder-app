from __future__ import annotations

from typing import Final

from assistant_core.graph.tool_summary import with_summary
from assistant_core.platform.types import JSONObject
from pydantic_ai import ModelRetry, RunContext
from pydantic_ai.messages import ToolReturn
from pydantic_ai.tools import ToolDefinition
from veupathdb.domain.strategy import CombineOp, walk

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.lead.dispatch_context import inner_context
from strategist.ai.lead.undo_target import strategy_to_undo_to
from strategist.ai.single.adoption import attach_the_controls, unknown_offer_message
from strategist.ai.single.replacing import ask_before_replacing
from strategist.ai.tools.standalone import strategy_edits
from strategist.ai.tools.standalone.strategy import WrittenTree, written_tree
from strategist.ai.tools.standalone.strategy_refusals import no_graph
from strategist.domain.strategy.minted_spec import minted_root
from strategist.domain.strategy.step_words import step_words
from strategist.services.eda.analysis_document import analysis_documents
from strategist.services.strategies.insert_saved import clone_saved_strategy
from strategist.services.strategies.strategy_inspect import (
    clone_strategy_by_signature,
)

OFFER_NOT_BUILT: Final = (
    "The offered strategy does not convert into steps the site can hold, so nothing "
    "was built and the strategy is unchanged. Tell the researcher, and build what "
    "the report measured with build_strategy if they ask."
)

NO_EARLIER_REVISION: Final = (
    "Nothing to undo: the conversation holds no strategy before the last change."
)

UNDO_DESCRIPTION: Final = (
    "Return the strategy to the revision it held before its last change, as the "
    "conversation stored it. Call it when the researcher asks to undo, rather than "
    "rebuilding the earlier strategy yourself."
)

ADOPT_DESCRIPTION: Final = (
    "Build the strategy a separation run offers, by that report's task "
    "id, and attach the controls it was measured with as a control set. Over a "
    "strategy that holds steps the researcher is asked first. Report the result "
    "from the report's counts before you call it."
)

INSERT_SAVED_DESCRIPTION: Final = (
    "Import a strategy on this conversation's site by saved_wdk_strategy_id "
    "(from read_my_strategies) OR by WDK import_signature (from a "
    "/workspace/strategies/import/<signature> URL). Pass exactly one. With "
    "target_step_id it joins the strategy to that step with operator. Without "
    "it the imported strategy replaces this conversation's strategy (asks "
    "first if steps already exist)."
)


def _reported(
    ctx: RunContext[LeadDeps], written: WrittenTree | None, done: str
) -> ToolReturn[JSONObject]:
    if written is None:
        return no_graph(inner_context(ctx), None)
    return with_summary(
        written.payload,
        action=done,
        result=written.size,
        ctx=ctx,
        status=written.status,
        extra=written.chunks,
    )


async def offered_where_strategy_exists(
    ctx: RunContext[LeadDeps], tool_def: ToolDefinition
) -> ToolDefinition | None:
    """Offer strategy-only actions only when the conversation holds steps."""
    graph = ctx.deps.runtime.strategy_session.get_graph(None)
    if graph is not None and graph.steps:
        return tool_def
    return None


async def offered_where_separation_exists(
    ctx: RunContext[LeadDeps], tool_def: ToolDefinition
) -> ToolDefinition | None:
    """Offer separation adoption only when separation offers exist."""
    return tool_def if ctx.deps.state.domain.separation_offers else None


async def undo_last_change(ctx: RunContext[LeadDeps]) -> ToolReturn[JSONObject]:
    graph = ctx.deps.runtime.strategy_session.get_graph(None)
    live = None if graph is None else graph.to_strategy_ast()
    pair = await strategy_to_undo_to(ctx.deps, live, NO_EARLIER_REVISION)
    root = pair.stored.root
    written = await written_tree(
        inner_context(ctx), root, vouched=analysis_documents(walk(root))
    )
    return _reported(ctx, written, "Undid the last change")


async def insert_saved_strategy(
    ctx: RunContext[LeadDeps],
    saved_wdk_strategy_id: int | None = None,
    *,
    import_signature: str | None = None,
    target_step_id: str | None = None,
    operator: CombineOp = CombineOp.INTERSECT,
) -> ToolReturn[JSONObject]:
    if (saved_wdk_strategy_id is None) == (import_signature is None):
        msg = "Pass exactly one of saved_wdk_strategy_id or import_signature."
        raise ModelRetry(msg)
    site_id = ctx.deps.runtime.site_id
    if target_step_id is not None:
        if saved_wdk_strategy_id is not None:
            return await strategy_edits.insert_saved_strategy(
                inner_context(ctx),
                target_step_id,
                saved_wdk_strategy_id,
                operator=operator,
            )
        cloned = await clone_strategy_by_signature(site_id, import_signature or "")
        return await strategy_edits.insert_saved_strategy(
            inner_context(ctx),
            target_step_id,
            cloned.wdk_strategy_id,
            operator=operator,
            preloaded=cloned,
        )
    ask_before_replacing(ctx)
    if saved_wdk_strategy_id is not None:
        cloned = await clone_saved_strategy(site_id, saved_wdk_strategy_id)
    else:
        cloned = await clone_strategy_by_signature(site_id, import_signature or "")
    written = await written_tree(
        inner_context(ctx), cloned.root, vouched=analysis_documents(walk(cloned.root))
    )
    return _reported(ctx, written, "Used a saved strategy")


async def adopt_separating_strategy(
    ctx: RunContext[LeadDeps], task_id: str
) -> ToolReturn[JSONObject]:
    offers = ctx.deps.state.domain.separation_offers
    if task_id not in offers:
        raise ModelRetry(unknown_offer_message(task_id, offers))
    offer = offers[task_id]
    root = minted_root(offer.spec)
    if root is None:
        raise ModelRetry(OFFER_NOT_BUILT)
    ask_before_replacing(ctx)
    written = await written_tree(inner_context(ctx), root, words=step_words(offer.spec))
    await attach_the_controls(ctx.deps, offer)
    return _reported(ctx, written, "Built the offered strategy")
