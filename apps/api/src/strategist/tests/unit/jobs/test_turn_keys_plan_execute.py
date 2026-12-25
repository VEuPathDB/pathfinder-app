"""turn_keys verifies payer access for plan-execute planner and executor models."""

from __future__ import annotations

from collections.abc import Iterable
from uuid import UUID, uuid4

import pytest
from assistant_core.spec import AssistantSpec
from pydantic_ai.ui.vercel_ai.request_types import TextUIPart, UIMessage

from strategist.ai.conversation.request_body import ChatRequestBody
from strategist.assistants.strategist_spec import build_strategist_spec
from strategist.domain.provider_keys import ProviderKeyring
from strategist.jobs import turn_keys as turn_keys_module
from strategist.platform.tiers import resolve_plan_execute_pair
from strategist.tests.unit.ai.conversation._turn_drive import stub_writer


def _body(plan_execute: bool) -> ChatRequestBody:
    return ChatRequestBody(
        conversation_id=uuid4(),
        site_id="plasmodb",
        mode="build",
        plan_execute=plan_execute,
        plan_execute_provider="openai",
        messages=[
            UIMessage(
                id="m1",
                role="user",
                parts=[TextUIPart(text="Build a kinase strategy")],
            )
        ],
    )


async def test_turn_keys_checks_plan_execute_pair_models(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen_models: list[str] = []

    async def _empty_keyring(user_id: UUID) -> ProviderKeyring:
        del user_id
        return ProviderKeyring()

    def _capture_payers(
        models: Iterable[str],
        statuses: object,
    ) -> None:
        del statuses
        seen_models.extend(models)

    async def _no_refusals(user_id: UUID, refusals: object) -> None:
        del user_id, refusals

    monkeypatch.setattr(turn_keys_module, "load_keyring", _empty_keyring)
    monkeypatch.setattr(turn_keys_module, "require_payers", _capture_payers)
    monkeypatch.setattr(turn_keys_module, "record_refusals", _no_refusals)

    spec: AssistantSpec = build_strategist_spec()
    pair = resolve_plan_execute_pair("openai")
    async with turn_keys_module.turn_keys(
        user_id=uuid4(),
        spec=spec,
        body=_body(plan_execute=True),
        writer=stub_writer(),
    ):
        pass

    assert seen_models[-2:] == [pair.planner.model_id, pair.executor.model_id]
