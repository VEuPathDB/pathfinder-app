from __future__ import annotations

from collections.abc import Mapping

from strategist.ai.graph.turn_records import CreatedControlSet
from strategist.ai.lead.deps import LeadDeps
from strategist.domain.evidence import NamedControlSet
from strategist.domain.separation import AttachedControls, SeparationOffer
from strategist.services.evidence.control_sets import (
    create_control_set,
    new_control_set,
)


def unknown_offer_message(task_id: str, offers: Mapping[str, SeparationOffer]) -> str:
    held = ", ".join(sorted(offers)) or "none"
    return (
        f"No separation run of this conversation has task id {task_id!r}. The runs "
        f"that offered a strategy: {held}. Call adopt_separating_strategy with "
        f"the task id of the report you are offering."
    )


async def attach_the_controls(
    deps: LeadDeps, offer: SeparationOffer
) -> AttachedControls:
    runtime = deps.runtime
    positives = sorted([*offer.positive.returned, *offer.positive.not_returned])
    negatives = sorted([*offer.negative.returned, *offer.negative.not_returned])
    async with runtime.db_session_factory() as session:
        created = await create_control_set(
            session,
            new_control_set(
                name=(
                    f"Separation controls: {len(positives)} positive, "
                    f"{len(negatives)} negative"
                ),
                site_id=runtime.site_id,
                record_type=offer.record_type,
                positive_ids=positives,
                negative_ids=negatives,
                source="separation",
            ),
            user_id=runtime.user_id,
            conversation_id=deps.conversation_id,
        )
        await session.commit()
    deps.state.turn_markers.record_control_set(
        CreatedControlSet(id=created.id, name=created.name),
    )
    deps.state.domain.attach_control_set(
        NamedControlSet(id=created.id, name=created.name)
    )
    return AttachedControls(
        task_id=offer.task_id,
        control_set_id=created.id,
        positives=positives,
        negatives=negatives,
    )
