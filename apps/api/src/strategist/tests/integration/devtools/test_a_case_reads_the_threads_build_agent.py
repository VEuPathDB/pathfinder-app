from __future__ import annotations

import pytest
from assistant_core.platform.db import async_session_factory

from strategist.devtools.eval_runner import stored_build_agent
from strategist.domain.modes import BuildAgent
from strategist.platform.config import get_settings
from strategist.platform.identity import STRATEGIST_ASSISTANT_ID
from strategist.services.conversations.thread_mode import open_thread_mode
from strategist.tests._support.audit import seed_thread

pytestmark = pytest.mark.usefixtures("patch_app_db_engine", "db_cleaner")


@pytest.mark.parametrize("opened_on", ["pipeline", "single"])
async def test_a_case_reads_the_build_agent_its_thread_was_opened_on(
    monkeypatch: pytest.MonkeyPatch, opened_on: BuildAgent
) -> None:
    owner = await seed_thread()
    monkeypatch.setattr(get_settings(), "build_agent", opened_on)
    async with async_session_factory() as session:
        await open_thread_mode(
            session,
            conversation_id=owner.conversation_id,
            assistant_id=STRATEGIST_ASSISTANT_ID,
        )
        await session.commit()
    flipped: BuildAgent = "pipeline" if opened_on == "single" else "single"
    monkeypatch.setattr(get_settings(), "build_agent", flipped)

    assert await stored_build_agent(owner.conversation_id) == opened_on
