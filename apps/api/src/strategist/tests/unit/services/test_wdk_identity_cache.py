"""Concurrent identity lookups for one token coalesce onto a single site read."""

from __future__ import annotations

import asyncio
from uuid import UUID

import pytest

from strategist.platform.readiness import get_readiness, reset_readiness
from strategist.services import wdk_identity

_USER = UUID("aa873910-0000-4000-8000-000000000077")


async def test_concurrent_lookups_for_the_same_token_call_wdk_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    wdk_identity._identities.clear()
    reset_readiness()
    get_readiness().mark_catalog_ready("plasmodb")
    calls = 0

    async def _slow_email(token: str, site_id: str) -> str | None:
        nonlocal calls
        del token, site_id
        calls += 1
        await asyncio.sleep(0.05)
        return "researcher@upenn.edu"

    class _Session:
        async def __aenter__(self) -> _Session:
            return self

        async def __aexit__(self, *args: object) -> None:
            return None

        async def commit(self) -> None:
            return None

    async def _get_or_create(session: object, email: str) -> UUID:
        del session, email
        return _USER

    monkeypatch.setattr(wdk_identity, "resolve_registered_email", _slow_email)
    monkeypatch.setattr(wdk_identity, "get_or_create_user_id", _get_or_create)
    monkeypatch.setattr(wdk_identity, "async_session_factory", _Session)

    results = await asyncio.gather(
        wdk_identity.resolve_veupathdb_user_id("same.tok", "plasmodb"),
        wdk_identity.resolve_veupathdb_user_id("same.tok", "plasmodb"),
        wdk_identity.resolve_veupathdb_user_id("same.tok", "plasmodb"),
    )

    assert tuple(results) == (_USER, _USER, _USER)
    assert calls == 1
    wdk_identity._identities.clear()
    reset_readiness()
