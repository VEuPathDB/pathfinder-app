from __future__ import annotations

from typing import cast
from uuid import UUID, uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from strategist.domain.modes import BuildAgent, KeptThreadMode
from strategist.platform.config import get_settings
from strategist.services.conversations import thread_mode
from strategist.services.conversations.thread_mode import keep_thread_mode

SESSION = cast("AsyncSession", object())


@pytest.mark.parametrize("build_agent", ["pipeline", "single"])
async def test_a_kept_mode_carries_the_deployments_build_agent(
    monkeypatch: pytest.MonkeyPatch, build_agent: BuildAgent
) -> None:
    written: list[tuple[UUID, KeptThreadMode]] = []

    async def _write(
        session: AsyncSession, *, conversation_id: UUID, kept: KeptThreadMode
    ) -> None:
        del session
        written.append((conversation_id, kept))

    monkeypatch.setattr(thread_mode, "write_thread_mode_row", _write)
    monkeypatch.setattr(get_settings(), "build_agent", build_agent)
    conversation_id = uuid4()

    await keep_thread_mode(SESSION, conversation_id=conversation_id, mode="explore")

    assert written == [
        (conversation_id, KeptThreadMode(mode="explore", build_agent=build_agent))
    ]
