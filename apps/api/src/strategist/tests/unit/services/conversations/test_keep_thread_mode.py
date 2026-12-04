from __future__ import annotations

from uuid import UUID, uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from strategist.domain.modes import KeptThreadMode
from strategist.services.conversations import thread_mode
from strategist.services.conversations.thread_mode import keep_thread_mode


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


async def test_a_kept_mode_is_written_for_the_thread(
    written: list[tuple[UUID, KeptThreadMode]],
) -> None:
    conversation_id = uuid4()

    await keep_thread_mode(
        AsyncSession(), conversation_id=conversation_id, mode="explore"
    )

    assert written == [(conversation_id, KeptThreadMode(mode="explore"))]
