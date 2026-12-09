"""Worker boundary: run_chat_turn sets the ctxvar from the payload."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any, Self
from uuid import UUID, uuid4

import pytest
from assistant_core.conversation.deadline import CheckpointTimeoutError
from assistant_core.graph.stream_events import turn_usage_event
from assistant_core.platform.context import DEFAULT_APPLICATION_ID, application_id_ctx
from assistant_core.spec import AssistantSpec
from assistant_core.tasks import scope
from prometheus_client import REGISTRY
from pydantic_ai.ui.vercel_ai.response_types import FinishChunk
from veupathdb.auth_context import veupathdb_auth_token_ctx

from strategist.ai.conversation import turn_failure
from strategist.ai.conversation.request_body import ChatRequestBody
from strategist.assistants.registry import (
    get_assistant_registry,
    prompt_reader_model,
)
from strategist.assistants.strategist_spec import build_strategist_spec
from strategist.domain.provider_keys import KeyableProvider, KeyRefusal, ProviderKeyring
from strategist.jobs import turn_keys
from strategist.jobs.impls import chat_turn_impl
from strategist.jobs.impls.chat_turn_impl import run_chat_turn
from strategist.jobs.payloads import ChatTurnPayload
from strategist.platform.pinned_model import pinned_model
from strategist.tests._support.models import OPENAI_FLAGSHIP

HOLDING_APPLICATION = "companion"


def _body() -> ChatRequestBody:
    return ChatRequestBody.model_validate(
        {
            "conversationId": str(uuid4()),
            "messages": [
                {
                    "id": str(uuid4()),
                    "role": "user",
                    "parts": [{"type": "text", "text": "hi"}],
                },
            ],
            "siteId": "plasmodb",
        },
    )


class _FakeGraph:
    async def ainvoke(self, *args: object, **kwargs: object) -> None:
        del args, kwargs


@asynccontextmanager
async def _fake_checkpointer_ctx(
    *args: object, **kwargs: object
) -> AsyncIterator[None]:
    del args, kwargs
    yield None


@asynccontextmanager
async def _fake_memory_ctx(*args: object, **kwargs: object) -> AsyncIterator[None]:
    del args, kwargs
    yield None


def _fake_build_graph(*args: object, **kwargs: object) -> _FakeGraph:
    del args, kwargs
    return _FakeGraph()


class _FakeRegistry:
    """Answers the real spec, with only its graph factory replaced."""

    def resolve(self, assistant_id: str) -> AssistantSpec:
        real = build_strategist_spec()
        assert real.assistant_id == assistant_id
        return real.model_copy(update={"build_graph": _fake_build_graph})

    def checkpoint_types(self) -> tuple[type, ...]:
        return get_assistant_registry().checkpoint_types()


class _ObservingRunTurn:
    """Records the ctxvar values at the moment run_turn is invoked."""

    def __init__(self) -> None:
        self.observed_token: str | object | None = _sentinel
        self.observed_application: str | None = None
        self.observed_pin: str | None = None
        self.call_count = 0

    async def __call__(self, **kwargs: Any) -> None:
        del kwargs
        self.observed_token = veupathdb_auth_token_ctx.get()
        self.observed_application = application_id_ctx.get()
        self.observed_pin = pinned_model()
        self.call_count += 1


_sentinel = object()


async def _holding_application(conversation_id: UUID) -> str:
    del conversation_id
    return HOLDING_APPLICATION


@pytest.fixture(autouse=True)
def _conversation_application(monkeypatch: pytest.MonkeyPatch) -> None:
    """The row lookup the worker uses to name its application."""
    monkeypatch.setattr(scope, "conversation_application_id", _holding_application)


async def _no_stored_keys(user_id: UUID) -> ProviderKeyring:
    del user_id
    return ProviderKeyring()


async def _nothing_refused(
    user_id: UUID, refusals: dict[KeyableProvider, KeyRefusal]
) -> None:
    del user_id, refusals


@pytest.fixture(autouse=True)
def _researcher_holds_no_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """The key rows the worker reads when a turn starts, and marks after it."""
    monkeypatch.setattr(turn_keys, "load_keyring", _no_stored_keys)
    monkeypatch.setattr(turn_keys, "record_refusals", _nothing_refused)


@pytest.mark.asyncio
async def test_run_chat_turn_sets_ctxvar_from_payload(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    observer = _ObservingRunTurn()
    monkeypatch.setattr(chat_turn_impl, "run_turn", observer)
    monkeypatch.setattr(
        chat_turn_impl,
        "lifespan_checkpointer",
        _fake_checkpointer_ctx,
    )
    monkeypatch.setattr(
        chat_turn_impl,
        "lifespan_memory_store",
        _fake_memory_ctx,
    )
    monkeypatch.setattr(chat_turn_impl, "get_assistant_registry", _FakeRegistry)

    payload = ChatTurnPayload(
        body=_body(),
        user_id=uuid4(),
        turn_id=uuid4(),
        veupathdb_auth_token="user-token-abc",
        assistant_id="strategist",
    )

    await run_chat_turn(payload.model_dump(mode="json", by_alias=True))

    assert observer.call_count == 1
    assert observer.observed_token == "user-token-abc"
    assert observer.observed_application == HOLDING_APPLICATION
    assert application_id_ctx.get() == DEFAULT_APPLICATION_ID


@pytest.mark.asyncio
async def test_a_pinned_payload_runs_the_turn_on_its_model(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    observer = _ObservingRunTurn()
    monkeypatch.setattr(chat_turn_impl, "run_turn", observer)
    monkeypatch.setattr(chat_turn_impl, "lifespan_checkpointer", _fake_checkpointer_ctx)
    monkeypatch.setattr(chat_turn_impl, "lifespan_memory_store", _fake_memory_ctx)
    monkeypatch.setattr(chat_turn_impl, "get_assistant_registry", _FakeRegistry)
    payload = ChatTurnPayload(
        body=_body(),
        user_id=uuid4(),
        turn_id=uuid4(),
        assistant_id="strategist",
        pinned_model=OPENAI_FLAGSHIP,
    )

    await run_chat_turn(payload.model_dump(mode="json", by_alias=True))

    assert (observer.observed_pin, pinned_model()) == (OPENAI_FLAGSHIP, None)


@pytest.mark.asyncio
async def test_a_payload_that_names_no_pin_runs_the_turn_unpinned(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    observer = _ObservingRunTurn()
    monkeypatch.setattr(chat_turn_impl, "run_turn", observer)
    monkeypatch.setattr(chat_turn_impl, "lifespan_checkpointer", _fake_checkpointer_ctx)
    monkeypatch.setattr(chat_turn_impl, "lifespan_memory_store", _fake_memory_ctx)
    monkeypatch.setattr(chat_turn_impl, "get_assistant_registry", _FakeRegistry)
    queued = ChatTurnPayload(
        body=_body(), user_id=uuid4(), turn_id=uuid4(), assistant_id="strategist"
    ).model_dump(mode="json", by_alias=True)
    del queued["pinned_model"]

    await run_chat_turn(queued)

    assert (
        ChatTurnPayload.model_validate(queued).pinned_model,
        observer.call_count,
    ) == (
        None,
        1,
    )
    assert observer.observed_pin is None


@pytest.mark.asyncio
async def test_run_chat_turn_resets_ctxvar_after_run(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    observer = _ObservingRunTurn()
    monkeypatch.setattr(chat_turn_impl, "run_turn", observer)
    monkeypatch.setattr(
        chat_turn_impl,
        "lifespan_checkpointer",
        _fake_checkpointer_ctx,
    )
    monkeypatch.setattr(
        chat_turn_impl,
        "lifespan_memory_store",
        _fake_memory_ctx,
    )
    monkeypatch.setattr(chat_turn_impl, "get_assistant_registry", _FakeRegistry)

    assert veupathdb_auth_token_ctx.get() is None
    payload = ChatTurnPayload(
        body=_body(),
        user_id=uuid4(),
        turn_id=uuid4(),
        veupathdb_auth_token="user-token-xyz",
        assistant_id="strategist",
    )
    await run_chat_turn(payload.model_dump(mode="json", by_alias=True))
    assert observer.observed_token == "user-token-xyz"
    assert veupathdb_auth_token_ctx.get() is None


@pytest.mark.asyncio
async def test_run_chat_turn_tolerates_missing_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An anonymous caller (no cookie) dispatches with token=None. The
    worker still runs - WDK calls fall through to settings (service)."""
    observer = _ObservingRunTurn()
    monkeypatch.setattr(chat_turn_impl, "run_turn", observer)
    monkeypatch.setattr(
        chat_turn_impl,
        "lifespan_checkpointer",
        _fake_checkpointer_ctx,
    )
    monkeypatch.setattr(
        chat_turn_impl,
        "lifespan_memory_store",
        _fake_memory_ctx,
    )
    monkeypatch.setattr(chat_turn_impl, "get_assistant_registry", _FakeRegistry)

    payload = ChatTurnPayload(
        body=_body(),
        user_id=uuid4(),
        turn_id=uuid4(),
        assistant_id="strategist",
    )
    await run_chat_turn(payload.model_dump(mode="json", by_alias=True))

    assert (observer.observed_token, observer.call_count) == (None, 1)


class _RecordingWriter:
    """Keeps every chunk the job writes, in order."""

    def __init__(self, conversation_id: UUID, turn_id: UUID) -> None:
        self.conversation_id = conversation_id
        self.turn_id = turn_id
        self.chunks: list[dict[str, Any]] = []

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_exc: object) -> None:
        return None

    async def write(self, chunk: dict[str, Any]) -> int:
        self.chunks.append(chunk)
        return len(self.chunks)


@asynccontextmanager
async def _checkpointer_that_times_out(
    *args: object, **kwargs: object
) -> AsyncIterator[None]:
    del args, kwargs
    raise CheckpointTimeoutError(operation="setup", seconds=30.0)
    yield None


@pytest.mark.asyncio
async def test_a_turn_that_cannot_open_its_checkpointer_ends_visibly(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A failure before the graph runs still closes the turn on the wire."""
    writers: list[_RecordingWriter] = []

    def recording_writer(*, conversation_id: UUID, turn_id: UUID) -> _RecordingWriter:
        writers.append(_RecordingWriter(conversation_id, turn_id))
        return writers[-1]

    monkeypatch.setattr(chat_turn_impl, "ChatEventWriter", recording_writer)
    monkeypatch.setattr(
        chat_turn_impl, "lifespan_checkpointer", _checkpointer_that_times_out
    )
    monkeypatch.setattr(chat_turn_impl, "lifespan_memory_store", _fake_memory_ctx)
    monkeypatch.setattr(chat_turn_impl, "get_assistant_registry", _FakeRegistry)
    payload = ChatTurnPayload(
        body=_body(),
        user_id=uuid4(),
        turn_id=uuid4(),
        veupathdb_auth_token="user-token-abc",
        assistant_id="strategist",
    )

    with pytest.raises(CheckpointTimeoutError):
        await run_chat_turn(payload.model_dump(mode="json"))

    kinds = [chunk["type"] for chunk in writers[0].chunks]
    assert kinds == ["error", "data-turn-failed", "finish", "done"]
    assert writers[0].chunks[0]["errorText"] == turn_failure.STOPPED_BEFORE_IT_RAN
    assert "CheckpointTimeoutError" not in writers[0].chunks[0]["errorText"]
    assert writers[0].chunks[2]["finishReason"] == "error"


class _UsageWritingRunTurn:
    async def __call__(self, **kwargs: Any) -> None:
        writer = kwargs["writer"]
        for chunk in (
            turn_usage_event(total_tokens=240, cost_usd="0.003"),
            FinishChunk(finish_reason="stop"),
        ):
            await writer.write(
                chunk.model_dump(by_alias=True, mode="json", exclude_none=True)
            )


def _sample(name: str, labels: dict[str, str]) -> float:
    return REGISTRY.get_sample_value(name, labels) or 0.0


@pytest.mark.asyncio
async def test_a_worker_turn_counts_under_the_model_that_read_the_prompt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(chat_turn_impl, "run_turn", _UsageWritingRunTurn())
    monkeypatch.setattr(chat_turn_impl, "lifespan_checkpointer", _fake_checkpointer_ctx)
    monkeypatch.setattr(chat_turn_impl, "lifespan_memory_store", _fake_memory_ctx)
    monkeypatch.setattr(chat_turn_impl, "get_assistant_registry", _FakeRegistry)
    monkeypatch.setattr(chat_turn_impl, "ChatEventWriter", _RecordingWriter)
    model = prompt_reader_model("strategist", {})
    finished = {"assistant": "strategist", "outcome": "completed", "model": model}
    spent = {"model": model, "payer": "deployment"}
    before = _sample("strategist_chat_turns_finished_total", finished)
    tokens = _sample("strategist_model_tokens_total", spent)
    payload = ChatTurnPayload(
        body=_body(), user_id=uuid4(), turn_id=uuid4(), assistant_id="strategist"
    )

    await run_chat_turn(payload.model_dump(mode="json", by_alias=True))

    assert _sample("strategist_chat_turns_finished_total", finished) == before + 1
    assert _sample("strategist_model_tokens_total", spent) == tokens + 240
