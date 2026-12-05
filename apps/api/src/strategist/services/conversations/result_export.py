from __future__ import annotations

from uuid import UUID

from veupathdb.errors import ValidationError

from strategist.persistence.repositories import ConversationRepository
from strategist.services.conversations.authz import get_owned_thread
from strategist.services.export.links import ResultAsk
from strategist.services.export.step_report import StepReport, export_step_report
from strategist.services.strategies.session_factory import (
    build_strategy_session,
    persisted_graph,
)


async def export_the_result(
    repo: ConversationRepository,
    conversation_id: UUID,
    user_id: UUID,
    ask: ResultAsk,
) -> StepReport:
    conversation, strategy = await get_owned_thread(repo, conversation_id, user_id)
    session = build_strategy_session(
        site_id=conversation.site_id,
        strategy_graph=persisted_graph(conversation, strategy),
    )
    sync = session.sync_state
    step = ask.step or (None if sync is None else sync.wdk_root_step_id)
    if step is None:
        raise ValidationError(
            title="conversation has no built result",
            detail="the strategy of this conversation has no step on the site yet",
        )
    if step not in session.wdk_step_ids():
        raise ValidationError(
            title="step is not in this conversation",
            detail=f"the strategy of this conversation holds no step {step}",
        )
    return await export_step_report(
        conversation.site_id,
        step,
        output_format=ask.format,
        columns=ask.columns,
    )


__all__ = ["export_the_result"]
