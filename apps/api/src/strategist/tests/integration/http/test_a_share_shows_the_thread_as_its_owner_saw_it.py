from __future__ import annotations

import json
from uuid import UUID, uuid4

import httpx
import pytest
from assistant_core.persistence.models import ConversationEvent
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from starlette.types import ASGIApp

from strategist.ai.graph.state import StrategyDomainState
from strategist.persistence.models import User
from strategist.persistence.repositories.conversation_analysis import (
    read_analysis_row,
)
from strategist.services.eda import thread_surgery
from strategist.services.eda.catalog import UnknownEdaDatasetError
from strategist.tests.integration.http._share_support import (
    SERDE,
    anonymous,
    checkpoint_tables,
    seed_owners_state,
    seed_thread,
    share_path,
)
from strategist.tests.integration.http.conftest import client_for

pytestmark = pytest.mark.usefixtures(checkpoint_tables.__name__)

UPLOAD = "EDAUD_sF88g1cwo00gw"
NAME = "My 3D7 RNA-seq upload"

UPLOAD_READ = (
    {"type": "start", "messageId": "m-3"},
    {
        "type": "tool-input-start",
        "toolCallId": "c-9",
        "toolName": "open_study_analysis",
    },
    {
        "type": "tool-input-available",
        "toolCallId": "c-9",
        "toolName": "open_study_analysis",
        "input": {"datasetId": UPLOAD, "purpose": "gametocyte subset"},
    },
    {
        "type": "tool-output-available",
        "toolCallId": "c-9",
        "output": {"datasetId": UPLOAD, "studyDisplayName": NAME},
    },
    {
        "type": "data-eda.analysis-state",
        "id": "a-up-1",
        "data": {
            "siteId": "plasmodb",
            "datasetId": UPLOAD,
            "studyId": "STUDY_up_3d7",
            "analysisId": "a-up-1",
            "revision": 1,
            "studyDisplayName": NAME,
            "displayName": "gametocyte subset",
            "numFilters": 0,
            "numComputations": 0,
            "filters": [],
            "filterSummaries": [],
            "entityCounts": [],
            "canExportRows": True,
        },
    },
    {"type": "reasoning-delta", "id": "r-1", "delta": "The My 3D7 RNA"},
    {"type": "reasoning-delta", "id": "r-1", "delta": "-seq upload holds it."},
    {"type": "source-document", "sourceId": "s-1", "title": f"Study {UPLOAD}"},
    {"type": "finish"},
    {"type": "done"},
)


async def _seed_upload_read(
    session_maker: async_sessionmaker[AsyncSession], thread: UUID
) -> None:
    async with session_maker() as session:
        session.add_all(
            ConversationEvent(conversation_id=thread, chunk=chunk)
            for chunk in UPLOAD_READ
        )
        await session.commit()


async def test_the_snapshot_is_the_owners_thread_with_its_reads_and_uploads(
    app: ASGIApp,
    authed_client: httpx.AsyncClient,
    authed_user_id: UUID,
    session_maker: async_sessionmaker[AsyncSession],
) -> None:
    thread = await seed_thread(session_maker, authed_user_id)
    await seed_owners_state(session_maker, thread)
    await _seed_upload_read(session_maker, thread)
    made = (
        await authed_client.put(
            share_path(thread), json={"public": True, "allowCopy": False}
        )
    ).json()
    owned = await authed_client.get(f"/api/v1/conversations/{thread}/events/snapshot")

    async with anonymous(app) as viewer:
        got = await viewer.get(f"/api/v1/shared/{made['share']['token']}/snapshot")

    assert (owned.status_code, got.status_code) == (200, 200)
    assert got.json()["chunks"] == owned.json()["chunks"]
    assert [UPLOAD in got.text, NAME in got.text, "Malaria antigens" in got.text] == [
        True,
        True,
        True,
    ]


async def test_a_copy_keeps_the_owners_reads_and_drops_their_controls(
    app: ASGIApp,
    authed_client: httpx.AsyncClient,
    authed_user_id: UUID,
    session_maker: async_sessionmaker[AsyncSession],
    signed_in_to_veupathdb: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    del signed_in_to_veupathdb

    async def _not_the_viewers(site_id: str, dataset_id: str) -> None:
        del site_id
        raise UnknownEdaDatasetError(dataset_id, [])

    monkeypatch.setattr(thread_surgery, "resolve_dataset", _not_the_viewers)
    thread = await seed_thread(session_maker, authed_user_id)
    await seed_owners_state(session_maker, thread)
    await _seed_upload_read(session_maker, thread)
    made = (
        await authed_client.put(
            share_path(thread), json={"public": True, "allowCopy": True}
        )
    ).json()
    viewer_id = uuid4()
    async with session_maker() as session:
        session.add(User(id=viewer_id))
        await session.commit()

    async with client_for(app, viewer_id) as viewer:
        copied = await viewer.post(f"/api/v1/shared/{made['share']['token']}/copy")

    copy_id = UUID(copied.json()["id"])
    async with session_maker() as session:
        chunks = (
            await session.scalars(
                select(ConversationEvent.chunk).where(
                    ConversationEvent.conversation_id == copy_id
                )
            )
        ).all()
        study = await read_analysis_row(session, conversation_id=copy_id)
        row = (
            await session.execute(
                text(
                    "SELECT type, blob FROM checkpoint_blobs "
                    "WHERE thread_id = :thread AND channel = 'domain'"
                ),
                {"thread": str(copy_id)},
            )
        ).one()
    domain = StrategyDomainState.model_validate(
        SERDE.loads_typed((row.type, bytes(row.blob)))
    )
    copy = json.dumps(list(chunks))
    assert copied.status_code == 200
    assert [UPLOAD in copy, NAME in copy, "Malaria antigens" in copy] == [
        True,
        True,
        True,
    ]
    assert (domain.control_sets, study) == ([], None)
