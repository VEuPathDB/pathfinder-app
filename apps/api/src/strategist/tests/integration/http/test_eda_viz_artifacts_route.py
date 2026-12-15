"""Owner, shared, and fork access for compressed EDA plot artifacts."""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest
from assistant_core.persistence.models import Conversation, ConversationEvent, Message
from fastapi import FastAPI
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from veupathdb.eda import VolcanoStatsResponse, VolcanoStatsRow

from strategist.platform.identity import STRATEGIST_ASSISTANT_ID
from strategist.services.conversations.fork import fork_conversation
from strategist.services.conversations.sharing import ShareSettings, set_share
from strategist.services.eda.compute import DEFAULT_VOLCANO_CUT, volcano_view
from strategist.services.eda.viz_artifacts import store_viz_artifact
from strategist.tests.integration.http._share_support import anonymous
from strategist.tests.integration.http.conftest import (
    first_frame_client_for,
    make_user,
)

pytestmark = pytest.mark.asyncio


async def _seed_thread(
    session: AsyncSession,
    *,
    user_id: UUID,
    conversation_id: UUID,
) -> None:
    session.add(
        Conversation(
            id=conversation_id,
            user_id=user_id,
            site_id="plasmodb",
            name="DE thread",
            assistant_id=STRATEGIST_ASSISTANT_ID,
        ),
    )
    await session.commit()


async def _store_sample(conversation_id: UUID) -> UUID:
    stats = VolcanoStatsResponse(
        effect_size_label="log2(Fold Change)",
        statistics=[
            VolcanoStatsRow(
                point_id="PF3D7_0100200",
                effect_size="2.5",
                p_value="0.001",
                adjusted_p_value="0.01",
            ),
            VolcanoStatsRow(
                point_id="PF3D7_0100300",
                effect_size="-1.8",
                p_value="0.02",
                adjusted_p_value="0.05",
            ),
        ],
    )
    view = volcano_view(stats, thresholds=DEFAULT_VOLCANO_CUT)
    return await store_viz_artifact(conversation_id=conversation_id, view=view)


async def test_owner_route_returns_artifact_and_refuses_stranger(
    app: FastAPI,
    patch_app_db_engine: None,
    session_maker: async_sessionmaker[AsyncSession],
    db_cleaner: None,
    signed_in_to_veupathdb: None,
) -> None:
    del patch_app_db_engine, db_cleaner, signed_in_to_veupathdb
    async with session_maker() as session:
        owner = await make_user(session)
        stranger = await make_user(session)
        conversation_id = uuid4()
        await _seed_thread(session, user_id=owner.id, conversation_id=conversation_id)
    artifact_id = await _store_sample(conversation_id)

    async with first_frame_client_for(app, owner.id, wdk_token="test-token") as client:
        ok = await client.get(f"/api/v1/eda/viz/{artifact_id}")
        assert ok.status_code == 200
        body = ok.json()
        assert body["retainedUpIds"] == ["PF3D7_0100200"]
        assert body["retainedDownIds"] == ["PF3D7_0100300"]
        assert len(body["points"]) == 2

        missing = await client.get(f"/api/v1/eda/viz/{uuid4()}")
        assert missing.status_code == 404

    async with first_frame_client_for(
        app, stranger.id, wdk_token="test-token"
    ) as stranger_client:
        refused = await stranger_client.get(f"/api/v1/eda/viz/{artifact_id}")
        assert refused.status_code in (403, 404)


async def test_shared_route_serves_public_and_password_guarded_artifacts(
    app: FastAPI,
    patch_app_db_engine: None,
    session_maker: async_sessionmaker[AsyncSession],
    db_cleaner: None,
) -> None:
    del patch_app_db_engine, db_cleaner
    async with session_maker() as session:
        owner = await make_user(session)
        conv_a = uuid4()
        conv_b = uuid4()
        await _seed_thread(session, user_id=owner.id, conversation_id=conv_a)
        await _seed_thread(session, user_id=owner.id, conversation_id=conv_b)
        change = await set_share(
            session,
            conversation_id=conv_a,
            user_id=owner.id,
            settings=ShareSettings(public=False, allow_copy=False),
        )
    artifact_a = await _store_sample(conv_a)
    artifact_b = await _store_sample(conv_b)
    assert change.password is not None

    async with anonymous(app) as viewer:
        locked = await viewer.get(
            f"/api/v1/shared/{change.share.token}/eda/viz/{artifact_a}"
        )
        assert locked.status_code == 403

        opened = await viewer.get(
            f"/api/v1/shared/{change.share.token}/eda/viz/{artifact_a}",
            headers={"X-Share-Password": change.password},
        )
        assert opened.status_code == 200
        assert opened.json()["retainedUpIds"] == ["PF3D7_0100200"]

        wrong_thread = await viewer.get(
            f"/api/v1/shared/{change.share.token}/eda/viz/{artifact_b}",
            headers={"X-Share-Password": change.password},
        )
        assert wrong_thread.status_code == 404


async def test_fork_clones_viz_artifact_and_rewrites_chunk_reference(
    app: FastAPI,
    patch_app_db_engine: None,
    session_maker: async_sessionmaker[AsyncSession],
    db_cleaner: None,
    signed_in_to_veupathdb: None,
) -> None:
    del patch_app_db_engine, db_cleaner, signed_in_to_veupathdb
    async with session_maker() as session:
        owner = await make_user(session)
        src_conv = uuid4()
        await _seed_thread(session, user_id=owner.id, conversation_id=src_conv)
        artifact_id = await _store_sample(src_conv)

        msg_id = uuid4()
        session.add(
            Message(id=msg_id, conversation_id=src_conv, role="user", metadata_={})
        )
        session.add(
            ConversationEvent(
                conversation_id=src_conv,
                turn_id=msg_id,
                chunk={
                    "type": "data-eda.viz",
                    "data": {"artifactId": str(artifact_id), "chart": "volcano"},
                },
            )
        )
        await session.commit()

        forked = await fork_conversation(
            session,
            source_conversation_id=src_conv,
            from_message_id=msg_id,
            user_id=owner.id,
        )
        await session.commit()

        events = list(
            await session.scalars(
                select(ConversationEvent).where(
                    ConversationEvent.conversation_id == forked.id
                )
            )
        )
        assert len(events) == 1
        cloned_id = events[0].chunk["data"]["artifactId"]
        assert cloned_id != str(artifact_id)

        async with first_frame_client_for(
            app, owner.id, wdk_token="test-token"
        ) as client:
            res = await client.get(f"/api/v1/eda/viz/{cloned_id}")
            assert res.status_code == 200
            assert res.json()["retainedUpIds"] == ["PF3D7_0100200"]
