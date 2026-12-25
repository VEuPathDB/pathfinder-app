"""The researcher's provider keys, for the one turn a worker runs.

The worker reads the keys by user id, never from a job payload, and holds them
in a context scope for the turn alone. A turn nobody may pay for is refused
before its graph runs; a key a provider refused during the turn is marked after.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import UUID

from assistant_core.conversation.event_writer import ChatWriter
from assistant_core.platform.types import ModelProvider
from assistant_core.spec import AssistantSpec

from strategist.ai.conversation.request_body import ChatRequestBody
from strategist.ai.conversation.turn_failure import turn_closed_on_failure
from strategist.assistants.registry import prompt_reader_model, turn_role_models
from strategist.domain.provider_keys import KEYABLE_PROVIDERS
from strategist.platform.model_keys import (
    ProviderBuilder,
    attach_keyring,
    build_provider,
)
from strategist.platform.tiers import resolve_plan_execute_pair
from strategist.services.provider_keys import (
    load_keyring,
    record_refusals,
    require_payers,
)


@asynccontextmanager
async def turn_keys(
    *,
    user_id: UUID,
    spec: AssistantSpec,
    body: ChatRequestBody,
    writer: ChatWriter,
    build: ProviderBuilder = build_provider,
) -> AsyncIterator[None]:
    """Run one turn under the researcher's keys, or end it with the refusal.

    ``build`` makes the provider client each model call sends a key through.
    """
    async with turn_closed_on_failure(writer):
        keyring = await load_keyring(user_id)
        roles = turn_role_models(spec.assistant_id, body.runtime_phase_models)
        models = list(roles.values())
        if body.plan_execute:
            provider: ModelProvider | None = body.plan_execute_provider
            if provider is None:
                reader_provider = prompt_reader_model(
                    spec.assistant_id, body.runtime_phase_models
                ).partition(":")[0]
                provider = next(
                    (k for k in KEYABLE_PROVIDERS if k == reader_provider),
                    None,
                )
            pair = resolve_plan_execute_pair(provider)
            models.extend((pair.planner.model_id, pair.executor.model_id))
        require_payers(models, keyring.statuses())
    with attach_keyring(keyring, build) as keys:
        try:
            yield
        finally:
            await record_refusals(user_id, keys.refusals)


__all__ = ["turn_keys"]
