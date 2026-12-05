"""The tail streams only while a live worker holds the thread."""

from __future__ import annotations

import asyncio
from uuid import UUID, uuid4

import httpx
import pytest
from assistant_core.conversation import event_stream
from assistant_core.conversation.event_writer import ChatEventWriter
from assistant_core.conversation.ui_message_reducer import user_message_chunk
from assistant_core.graph.stream_events import turn_status_event
from assistant_core.persistence.models import BackgroundTask, Conversation
from assistant_core.persistence.repositories.conversation import ConversationRepository
from assistant_core.platform import db
from assistant_core.platform.config import get_runtime_settings
from assistant_core.tasks.chat_turn import defer_chat_turn
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from strategist.jobs.app import procrastinate_app
from strategist.services.conversations.turn_liveness import turn_is_in_flight
from strategist.tests._support.worker_heartbeat import (
    clear_workers,
    insert_worker_heartbeat,
)
from strategist.transport.http.routers.conversations import events

_TAIL_CEILING_SECONDS = 10.0


async def _open_turn(conversation_id: UUID) -> ChatEventWriter:
    """Write the prompt and the queued status a dispatched turn leaves."""
    writer = ChatEventWriter(conversation_id=conversation_id, turn_id=uuid4())
    await writer.write(
        user_message_chunk(
            message_id=str(uuid4()),
            parts=[{"type": "text", "text": "count the kinases"}],
        ),
    )
    await writer.write(
        turn_status_event(label="Queued").model_dump(
            by_alias=True,
            mode="json",
            exclude_none=True,
        ),
    )
    return writer


async def _queue_turn_job(writer: ChatEventWriter) -> None:
    await defer_chat_turn(
        conversation_id=writer.conversation_id,
        payload={
            "turnId": str(writer.turn_id),
            "body": {"conversationId": str(writer.conversation_id)},
        },
    )


async def _take_job(conversation_id: UUID) -> None:
    """Move the thread's queued job to the state a worker running it has."""
    async with db.async_session_factory() as session:
        await session.execute(
            text(
                "UPDATE procrastinate_jobs SET status = 'doing' "
                "WHERE lock = :lock AND status = 'todo'",
            ),
            {"lock": str(conversation_id)},
        )
        await session.commit()


async def _tail(
    api_client: httpx.AsyncClient,
    conversation_id: UUID,
    after: int = 0,
) -> httpx.Response:
    return await asyncio.wait_for(
        api_client.get(
            f"/api/v1/conversations/{conversation_id}/events",
            params={"after": str(after)},
            timeout=_TAIL_CEILING_SECONDS,
        ),
        timeout=_TAIL_CEILING_SECONDS,
    )


async def _tail_until_done(
    api_client: httpx.AsyncClient,
    writer: ChatEventWriter,
    monkeypatch: pytest.MonkeyPatch,
    after: int = 0,
) -> httpx.Response:
    """Tail the thread, and terminate the turn once the tail has decided that
    the turn is in flight."""
    decided = asyncio.Event()

    async def _deciding(
        session: AsyncSession, *, conversation_id: UUID, user_id: UUID
    ) -> bool:
        in_flight = await turn_is_in_flight(
            session, conversation_id=conversation_id, user_id=user_id
        )
        decided.set()
        return in_flight

    monkeypatch.setattr(events, "turn_is_in_flight", _deciding)

    async def _finish() -> None:
        await asyncio.wait_for(decided.wait(), timeout=_TAIL_CEILING_SECONDS)
        await writer.write({"type": "done"})

    finisher = asyncio.create_task(_finish())
    response = await _tail(api_client, writer.conversation_id, after=after)
    await finisher
    return response


async def test_a_tail_on_a_turn_no_job_holds_answers_204(
    patch_app_db_engine: None,
    api_client: httpx.AsyncClient,
    conversation: Conversation,
) -> None:
    """An open log whose job is gone is a dead turn, not a running one."""
    del patch_app_db_engine
    await _open_turn(conversation.id)
    await clear_workers()
    await insert_worker_heartbeat(age_seconds=2)

    response = await _tail(api_client, conversation.id)

    await clear_workers()
    assert response.status_code == 204


async def test_a_tail_on_a_job_no_worker_beats_for_answers_204(
    patch_app_db_engine: None,
    api_client: httpx.AsyncClient,
    conversation: Conversation,
) -> None:
    """A job procrastinate never released is not a turn anyone is writing."""
    del patch_app_db_engine
    writer = await _open_turn(conversation.id)
    await clear_workers()
    await insert_worker_heartbeat(age_seconds=600)

    async with procrastinate_app.open_async():
        await _queue_turn_job(writer)
        await _take_job(conversation.id)
        response = await _tail(api_client, conversation.id)

    await clear_workers()
    assert response.status_code == 204


async def test_a_tail_streams_while_the_turns_job_waits(
    patch_app_db_engine: None,
    api_client: httpx.AsyncClient,
    conversation: Conversation,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The same open log streams while its chat turn is still queued."""
    del patch_app_db_engine
    writer = await _open_turn(conversation.id)
    await clear_workers()
    await insert_worker_heartbeat(age_seconds=2)

    async with procrastinate_app.open_async():
        await _queue_turn_job(writer)
        response = await _tail_until_done(api_client, writer, monkeypatch)

    await clear_workers()
    assert response.status_code == 200
    assert "[DONE]" in response.text


async def test_a_tail_streams_while_the_turns_job_runs(
    patch_app_db_engine: None,
    api_client: httpx.AsyncClient,
    conversation: Conversation,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A job a live worker has taken streams too, not only a queued one."""
    del patch_app_db_engine
    writer = await _open_turn(conversation.id)
    await clear_workers()
    await insert_worker_heartbeat(age_seconds=2)

    async with procrastinate_app.open_async():
        await _queue_turn_job(writer)
        await _take_job(conversation.id)
        response = await _tail_until_done(api_client, writer, monkeypatch)

    await clear_workers()
    assert response.status_code == 200
    assert "[DONE]" in response.text


async def test_no_cache_or_proxy_holds_a_streaming_tail(
    patch_app_db_engine: None,
    api_client: httpx.AsyncClient,
    conversation: Conversation,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    del patch_app_db_engine
    writer = await _open_turn(conversation.id)
    await clear_workers()
    await insert_worker_heartbeat(age_seconds=2)

    async with procrastinate_app.open_async():
        await _queue_turn_job(writer)
        response = await _tail_until_done(api_client, writer, monkeypatch)

    await clear_workers()
    assert (response.status_code, response.headers["cache-control"]) == (
        200,
        "no-cache, no-transform",
    )


async def test_a_tail_ends_when_its_thread_is_deleted_under_a_running_turn(
    patch_app_db_engine: None,
    api_client: httpx.AsyncClient,
    conversation: Conversation,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A turn that can write no done leaves no reader waiting on its thread."""
    del patch_app_db_engine
    quick = get_runtime_settings().model_copy(update={"sse_keepalive_seconds": 1})
    monkeypatch.setattr(event_stream, "get_runtime_settings", lambda: quick)
    writer = await _open_turn(conversation.id)
    await clear_workers()
    await insert_worker_heartbeat(age_seconds=2)
    decided = asyncio.Event()

    async def _deciding(
        session: AsyncSession, *, conversation_id: UUID, user_id: UUID
    ) -> bool:
        in_flight = await turn_is_in_flight(
            session, conversation_id=conversation_id, user_id=user_id
        )
        decided.set()
        return in_flight

    monkeypatch.setattr(events, "turn_is_in_flight", _deciding)

    async def _delete_the_thread() -> None:
        await asyncio.wait_for(decided.wait(), timeout=_TAIL_CEILING_SECONDS)
        async with db.async_session_factory() as session:
            repo = ConversationRepository(session)
            await repo.delete(await repo.removed_by_delete(conversation.id))
            await session.commit()

    async with procrastinate_app.open_async():
        await _queue_turn_job(writer)
        await _take_job(conversation.id)
        deleter = asyncio.create_task(_delete_the_thread())
        response = await _tail(api_client, conversation.id)
        await deleter

    await clear_workers()
    assert response.status_code == 200
    assert "[DONE]" not in response.text


async def test_a_tail_on_a_finished_turn_answers_204(
    patch_app_db_engine: None,
    api_client: httpx.AsyncClient,
    conversation: Conversation,
) -> None:
    """A log the turn closed needs no tail, job or no job."""
    del patch_app_db_engine
    writer = await _open_turn(conversation.id)
    await writer.write({"type": "done"})
    await clear_workers()
    await insert_worker_heartbeat(age_seconds=2)

    async with procrastinate_app.open_async():
        await _queue_turn_job(writer)
        response = await _tail(api_client, conversation.id)

    await clear_workers()
    assert response.status_code == 204


async def _task_row(conversation: Conversation, status: str) -> None:
    async with db.async_session_factory() as session:
        session.add(
            BackgroundTask(
                id=uuid4(),
                conversation_id=conversation.id,
                user_id=conversation.user_id,
                tool_name="optimize_search_parameters",
                tool_call_id="call-sweep",
                status=status,
                args={},
                estimated_duration_seconds=10,
            ),
        )
        await session.commit()


async def _closed_turn(conversation_id: UUID) -> tuple[ChatEventWriter, int]:
    writer = await _open_turn(conversation_id)
    return writer, await writer.write({"type": "done"})


@pytest.mark.parametrize("status", ["pending", "running", "result_ready"])
async def test_a_tail_streams_while_a_task_owes_the_thread_its_answer(
    patch_app_db_engine: None,
    api_client: httpx.AsyncClient,
    conversation: Conversation,
    monkeypatch: pytest.MonkeyPatch,
    status: str,
) -> None:
    """A parked call whose task has not delivered its answer keeps the thread in flight."""
    del patch_app_db_engine
    writer, end = await _closed_turn(conversation.id)
    await _task_row(conversation, status)
    await clear_workers()
    await insert_worker_heartbeat(age_seconds=2)

    response = await _tail_until_done(api_client, writer, monkeypatch, after=end)

    await clear_workers()
    assert (response.status_code, "[DONE]" in response.text) == (200, True)


async def test_a_tail_after_the_completion_turn_logged_its_end_answers_204(
    patch_app_db_engine: None,
    api_client: httpx.AsyncClient,
    conversation: Conversation,
) -> None:
    """A row still settling after its completion turn ended leaves nothing to tail."""
    del patch_app_db_engine
    writer, end = await _closed_turn(conversation.id)
    await _task_row(conversation, "resuming")
    await clear_workers()
    await insert_worker_heartbeat(age_seconds=2)

    async with procrastinate_app.open_async():
        await _queue_turn_job(writer)
        await _take_job(conversation.id)
        response = await _tail(api_client, conversation.id, after=end)

    await clear_workers()
    assert response.status_code == 204
