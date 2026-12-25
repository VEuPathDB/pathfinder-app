from __future__ import annotations

import contextlib
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, nullcontext
from dataclasses import dataclass
from typing import Any

from assistant_core.conversation.checkpointer import lifespan_checkpointer
from assistant_core.conversation.event_writer import ChatEventWriter
from assistant_core.memory.lifespan import lifespan_memory_store
from assistant_core.models.capture import capture_llm
from assistant_core.platform.logging import get_logger
from assistant_core.tasks.scope import (
    attach_conversation_application,
    attach_user_id,
)
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.store.postgres.aio import AsyncPostgresStore

from strategist.ai.conversation.turn_failure import turn_closed_on_failure
from strategist.ai.conversation.turn_runner import TurnRequest, run_turn
from strategist.assistants.registry import (
    get_assistant_registry,
    prompt_reader_model,
    turn_trace_labels,
)
from strategist.jobs.auth_context import attach_wdk_auth
from strategist.jobs.log_context import turn_log_context
from strategist.jobs.payloads import ChatTurnPayload
from strategist.jobs.turn_keys import turn_keys
from strategist.jobs.turn_metrics import metered_turn
from strategist.platform.config import get_settings
from strategist.platform.pinned_model import pin_model

logger = get_logger(__name__)


@dataclass(frozen=True)
class WorkerResources:
    saver: AsyncPostgresSaver
    store: AsyncPostgresStore
    graphs: dict[str, Any]


class _WorkerResourcesState:
    current: WorkerResources | None = None


@asynccontextmanager
async def use_worker_resources(
    resources: WorkerResources,
) -> AsyncIterator[None]:
    """Install worker-lifespan pooled checkpointer, store, and compiled graphs."""
    previous = _WorkerResourcesState.current
    _WorkerResourcesState.current = resources
    try:
        yield
    finally:
        _WorkerResourcesState.current = previous


async def run_chat_turn(payload: dict[str, Any]) -> None:
    """Drive one chat turn in the worker under the researcher's VEuPathDB token.

    Without it on ``veupathdb_auth_token_ctx``, every WDK call travels as the guest.
    """
    parsed = ChatTurnPayload.model_validate(payload)
    body = parsed.body

    registry = get_assistant_registry()
    spec = registry.resolve(parsed.assistant_id)

    settings = get_settings()
    with turn_log_context(parsed):
        async with (
            ChatEventWriter(
                conversation_id=body.conversation_id,
                turn_id=parsed.turn_id,
            ) as event_writer,
            metered_turn(
                assistant_id=spec.assistant_id,
                model_id=prompt_reader_model(spec.assistant_id, body.phase_models),
                writer=event_writer,
            ) as writer,
            attach_wdk_auth(parsed.veupathdb_auth_token),
            attach_user_id(parsed.user_id),
            attach_conversation_application(body.conversation_id),
            contextlib.AsyncExitStack() as stores,
        ):
            async with turn_closed_on_failure(writer):
                resources = _WorkerResourcesState.current
                if resources is not None and parsed.assistant_id in resources.graphs:
                    store = resources.store
                    graph = resources.graphs[parsed.assistant_id]
                else:
                    saver = await stores.enter_async_context(
                        lifespan_checkpointer(
                            settings.database_url,
                            checkpoint_types=registry.checkpoint_types(),
                        ),
                    )
                    store = await stores.enter_async_context(
                        lifespan_memory_store(settings.database_url),
                    )
                    graph = spec.build_graph(saver)

            capture = (
                capture_llm(parsed.capture_dir) if parsed.capture_dir else nullcontext()
            )
            with capture, pin_model(parsed.pinned_model):
                async with turn_keys(
                    user_id=parsed.user_id, spec=spec, body=body, writer=writer
                ):
                    await run_turn(
                        request=TurnRequest(
                            body=body,
                            user_id=parsed.user_id,
                            trace_labels=turn_trace_labels(
                                spec.assistant_id, body.phase_models
                            ),
                            approval_events_written=body.is_approval_resume,
                        ),
                        spec=spec,
                        compiled_graph=graph,
                        memory_store=store,
                        writer=writer,
                    )

        logger.info(
            "chat turn completed",
            has_veupathdb_auth=parsed.veupathdb_auth_token is not None,
        )
