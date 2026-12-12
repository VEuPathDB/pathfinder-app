"""Site-scoped memory purge via DELETE /user/data?siteId=..."""

from __future__ import annotations

from datetime import UTC, datetime

import httpx
from assistant_core.memory.schemas import MemoryValue
from assistant_core.memory.store import MemoryStore

from strategist.persistence.models import User
from strategist.tests.integration.http._user_data_purge import (
    SITE,
    api_client,
    db_session,
    seed_user,
)

__all__ = ["api_client", "db_session", "seed_user"]


async def test_clearing_one_site_deletes_only_site_scoped_memories(
    api_client: httpx.AsyncClient,
    app_memory_store: MemoryStore,
    seed_user: User,
) -> None:
    await app_memory_store.put(
        user_id=seed_user.id,
        value=MemoryValue(
            kind="knowledge",
            name="site fact",
            summary="plasmodb only",
            tags=[],
            site_id=SITE,
            content={},
            created_at=datetime.now(UTC),
        ),
    )
    await app_memory_store.put(
        user_id=seed_user.id,
        value=MemoryValue(
            kind="knowledge",
            name="global fact",
            summary="shared",
            tags=[],
            site_id=None,
            content={},
            created_at=datetime.now(UTC),
        ),
    )

    resp = await api_client.request(
        "DELETE", "/api/v1/user/data", params={"siteId": SITE}
    )

    assert resp.status_code == 200, resp.text
    assert resp.json()["deleted"]["memories"] == 1
    remaining = await app_memory_store.list_all(user_id=seed_user.id, kind="knowledge")
    assert [item.value.name for item in remaining] == ["global fact"]
