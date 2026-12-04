from __future__ import annotations

from uuid import UUID, uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from strategist.domain.modes import BuildAgent, KeptThreadMode
from strategist.platform.config import get_settings
from strategist.platform.identity import AUDIT_ASSISTANT_ID, STRATEGIST_ASSISTANT_ID
from strategist.services.conversations import thread_mode
from strategist.services.conversations.thread_mode import (
    keep_thread_mode,
    open_thread_mode,
)


@pytest.fixture
def written(monkeypatch: pytest.MonkeyPatch) -> list[tuple[UUID, KeptThreadMode]]:
    rows: list[tuple[UUID, KeptThreadMode]] = []

    async def _write(
        session: AsyncSession, *, conversation_id: UUID, kept: KeptThreadMode
    ) -> None:
        del session
        rows.append((conversation_id, kept))

    monkeypatch.setattr(thread_mode, "write_thread_mode_row", _write)
    return rows


@pytest.mark.parametrize("build_agent", ["pipeline", "single"])
async def test_a_thread_opened_here_takes_the_deployments_build_agent(
    monkeypatch: pytest.MonkeyPatch,
    written: list[tuple[UUID, KeptThreadMode]],
    build_agent: BuildAgent,
) -> None:
    monkeypatch.setattr(get_settings(), "build_agent", build_agent)
    conversation_id = uuid4()

    await open_thread_mode(
        AsyncSession(),
        conversation_id=conversation_id,
        assistant_id=STRATEGIST_ASSISTANT_ID,
    )

    assert written == [(conversation_id, KeptThreadMode(build_agent=build_agent))]


async def test_a_thread_of_another_assistant_opens_on_the_pipeline(
    monkeypatch: pytest.MonkeyPatch, written: list[tuple[UUID, KeptThreadMode]]
) -> None:
    monkeypatch.setattr(get_settings(), "build_agent", "single")
    conversation_id = uuid4()

    await open_thread_mode(
        AsyncSession(), conversation_id=conversation_id, assistant_id=AUDIT_ASSISTANT_ID
    )

    assert written == [(conversation_id, KeptThreadMode(build_agent="pipeline"))]


async def test_a_kept_mode_names_the_pipeline_whatever_the_setting(
    monkeypatch: pytest.MonkeyPatch, written: list[tuple[UUID, KeptThreadMode]]
) -> None:
    monkeypatch.setattr(get_settings(), "build_agent", "single")
    conversation_id = uuid4()

    await keep_thread_mode(
        AsyncSession(), conversation_id=conversation_id, mode="explore"
    )

    assert written == [
        (conversation_id, KeptThreadMode(mode="explore", build_agent="pipeline"))
    ]
