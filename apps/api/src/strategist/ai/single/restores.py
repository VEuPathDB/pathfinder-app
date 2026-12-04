from __future__ import annotations

from typing import Final

from assistant_core.platform.types import JSONObject
from pydantic_ai import ModelRetry, RunContext
from pydantic_ai.messages import ToolReturn
from veupathdb.domain.strategy import CombineOp

from strategist.ai.lead.dispatch_context import inner_context
from strategist.ai.lead.lead_adoption import attach_the_controls, unknown_offer_message
from strategist.ai.lead.sub_agent_dispatch import MintedSpec, mint
from strategist.ai.lead.sub_agent_tools import LeadDeps
from strategist.ai.lead.undo_target import strategy_to_undo_to
from strategist.ai.single.replacing import ask_before_replacing
from strategist.ai.tools.standalone import strategy, strategy_edits
from strategist.services.strategies.insert_saved import clone_saved_strategy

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
    "Build the strategy a separate_controls result offers, by that report's task "
    "id, and attach the controls it was measured with as a control set. Over a "
    "strategy that holds steps the researcher is asked first. Report the result "
    "from the report's counts before you call it."
)

INSERT_SAVED_DESCRIPTION: Final = (
    "Use one of the researcher's saved strategies, by the id read_my_strategies "
    "gives. With target_step_id it joins the saved strategy to that step with "
    "operator. Without it the saved strategy becomes the whole strategy, and over "
    "a strategy that holds steps the researcher is asked first."
)


async def undo_last_change(ctx: RunContext[LeadDeps]) -> ToolReturn[JSONObject]:
    graph = ctx.deps.runtime.strategy_session.get_graph(None)
    live = None if graph is None else graph.to_strategy_ast()
    pair = await strategy_to_undo_to(ctx.deps, live, NO_EARLIER_REVISION)
    return await strategy.write_tree(inner_context(ctx), pair.stored.root)


async def insert_saved_strategy(
    ctx: RunContext[LeadDeps],
    saved_wdk_strategy_id: int,
    target_step_id: str | None = None,
    operator: CombineOp = CombineOp.INTERSECT,
) -> ToolReturn[JSONObject]:
    if target_step_id is not None:
        return await strategy_edits.insert_saved_strategy(
            inner_context(ctx), target_step_id, saved_wdk_strategy_id, operator=operator
        )
    ask_before_replacing(ctx)
    cloned = await clone_saved_strategy(ctx.deps.runtime.site_id, saved_wdk_strategy_id)
    return await strategy.write_tree(inner_context(ctx), cloned.root)


async def adopt_separating_strategy(
    ctx: RunContext[LeadDeps], task_id: str
) -> ToolReturn[JSONObject]:
    offers = ctx.deps.state.domain.separation_offers
    if task_id not in offers:
        raise ModelRetry(unknown_offer_message(task_id, offers))
    offer = offers[task_id]
    match mint(offer.spec):
        case MintedSpec() as minted:
            pass
        case _:
            raise ModelRetry(OFFER_NOT_BUILT)
    ask_before_replacing(ctx)
    built = await strategy.write_tree(inner_context(ctx), minted.root)
    ctx.deps.state.domain.attached_controls = await attach_the_controls(ctx.deps, offer)
    return built
