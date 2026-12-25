from __future__ import annotations

from uuid import UUID, uuid4

from assistant_core.conversation.cancellation import stop_turns_and_wait
from assistant_core.conversation.event_stream import latest_turn_boundary
from assistant_core.conversation.event_writer import (
    ChatEventWriter,
    append_user_message_once,
)
from assistant_core.graph.approvals import approval_answer_events
from assistant_core.graph.stream_events import turn_status_event
from assistant_core.persistence.models import Conversation
from assistant_core.persistence.repositories.message import MessagesRepository
from assistant_core.platform.db import async_session_factory
from assistant_core.spec import AssistantSpec
from assistant_core.tasks.chat_turn import defer_chat_turn
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from strategist.ai.capabilities.metering import spend_charged_to
from strategist.ai.capabilities.security import scan_user_input
from strategist.ai.conversation._turn_helpers import extract_approval_responses
from strategist.ai.conversation.event_tail import event_tail
from strategist.ai.conversation.request_body import ChatRequestBody
from strategist.jobs.payloads import ChatTurnPayload
from strategist.platform.errors import AssistantMismatchError
from strategist.platform.langfuse.events import ProductEvent, record_product_event
from strategist.platform.metrics import CHAT_TURNS_STARTED
from strategist.services.audit.offered import require_audits_offered
from strategist.services.conversations.begin import (
    begin_conversation,
    refuse_a_thread_of_another_caller,
)
from strategist.services.conversations.thread_lock import hold_thread
from strategist.services.conversations.thread_mode import keep_thread_mode
from strategist.services.conversations.turn_slots import require_a_free_turn


async def dispatch(
    *,
    body: ChatRequestBody,
    session: AsyncSession,
    user_id: UUID,
    spec: AssistantSpec,
) -> Response:
    require_audits_offered(spec.assistant_id, body.site_id)
    existing = await refuse_a_thread_of_another_caller(
        session,
        conversation_id=body.conversation_id,
        user_id=user_id,
    )
    if not body.is_approval_resume:
        async with spend_charged_to(async_session_factory, user_id=user_id):
            await scan_user_input(body.last_user_text)
    async with hold_thread(body.conversation_id):
        after = await _enqueue_turn(
            body=body,
            session=session,
            user_id=user_id,
            spec=spec,
            existing=existing,
        )
    return event_tail(body.conversation_id, after=after)


async def _enqueue_turn(
    *,
    body: ChatRequestBody,
    session: AsyncSession,
    user_id: UUID,
    spec: AssistantSpec,
    existing: Conversation | None,
) -> int:
    """Persist the user message and enqueue a turn job.

    Two trigger modes:

    - Normal turn: ``messages[-1]`` is a user message -> persist + chunk it.
    - Approval resume: SDK v6 fired the request after
      ``chat.addToolApprovalResponse`` (no new user message) - skip the
      user-message persistence and chunk; the worker reads
      ``state.approval_responses`` from the request body and resumes the
      deferred tool.
    """
    await require_a_free_turn(
        session, user_id=user_id, conversation_id=body.conversation_id
    )
    begun = await begin_conversation(
        session=session,
        conversation_id=body.conversation_id,
        user_id=user_id,
        site_id=body.site_id,
        assistant_id=spec.assistant_id,
        existing=existing,
    )
    # The row is the authority. A concurrent first turn can create the thread
    # under another assistant between the resolve and the insert.
    if begun.conversation.assistant_id != spec.assistant_id:
        raise AssistantMismatchError(
            requested=spec.assistant_id,
            existing=begun.conversation.assistant_id,
        )
    if begun.is_new:
        record_product_event(
            ProductEvent(
                name="conversation_created",
                user_id=user_id,
                conversation_id=body.conversation_id,
                attributes={"assistant_id": spec.assistant_id, "site_id": body.site_id},
            ),
        )

    if not body.is_approval_resume:
        await stop_turns_and_wait([body.conversation_id])

        await MessagesRepository(session).insert_message(
            message_id=body.last_user_message_id,
            conversation_id=body.conversation_id,
            role="user",
            metadata={"siteId": body.site_id, "mode": body.mode},
        )
        await keep_thread_mode(
            session, conversation_id=body.conversation_id, mode=body.mode
        )
        await session.commit()

        # A regenerate sends the thread back ending at the same user message.
        # The log carries that message once, because a client rebuilds its
        # thread from the log and one id names one message.
        await append_user_message_once(
            conversation_id=body.conversation_id,
            turn_id=body.last_user_message_id,
            message_id=body.last_user_message_id,
            parts=body.last_user_parts,
        )
    elif begun.is_new:
        await session.commit()

    after = await latest_turn_boundary(body.conversation_id)

    turn_id = body.prior_assistant_message_id or uuid4()
    payload = ChatTurnPayload.from_context(
        body=body,
        user_id=user_id,
        turn_id=turn_id,
        assistant_id=spec.assistant_id,
    )
    # The status is persisted before the job exists, so it can never land after
    # the worker's first chunk.
    writer = ChatEventWriter(
        conversation_id=body.conversation_id,
        turn_id=turn_id,
    )
    await writer.write(
        turn_status_event(label="Queued").model_dump(
            by_alias=True,
            mode="json",
            exclude_none=True,
        ),
    )
    if body.is_approval_resume:
        for answer in approval_answer_events(extract_approval_responses(body)):
            await writer.write(
                answer.model_dump(by_alias=True, mode="json", exclude_none=True),
            )
    await defer_chat_turn(
        conversation_id=body.conversation_id,
        payload=payload.model_dump(mode="json", by_alias=True),
    )
    CHAT_TURNS_STARTED.labels(spec.assistant_id).inc()
    return after


__all__ = ["ChatRequestBody", "dispatch"]
