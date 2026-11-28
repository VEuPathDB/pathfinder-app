"""The site reads every hermetic chat turn needs, served from the recordings."""

from __future__ import annotations

from uuid import UUID

import pytest
from fastapi import FastAPI

from strategist.tests._support.recorded_searches import (
    serve_recorded_listing,
    serve_recorded_record_types,
)
from strategist.tests._support.site_organisms import serve_recorded_organisms
from strategist.tests.integration.http.conftest import client_for


@pytest.fixture(autouse=True)
def recorded_site_reads(monkeypatch: pytest.MonkeyPatch) -> None:
    """A turn's gate reads the site's organisms and record types; the site is refused."""
    serve_recorded_record_types(monkeypatch)
    serve_recorded_listing(monkeypatch)
    serve_recorded_organisms(monkeypatch)


@pytest.fixture
async def memory_turned_on(app: FastAPI, authed_user_id: UUID) -> None:
    async with client_for(app, authed_user_id) as client:
        response = await client.put("/api/v1/me/memory", json={"enabled": True})
    assert response.json() == {"enabled": True}
