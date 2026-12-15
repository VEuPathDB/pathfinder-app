"""Storage and retrieval for compressed differential expression plot artifacts."""

from __future__ import annotations

import gzip
from uuid import UUID

from assistant_core.conversation.authz import assert_owner
from assistant_core.platform.db import async_session_factory
from sqlalchemy.ext.asyncio import AsyncSession

from strategist.domain.eda_parts import EdaVizArtifactPayload, EdaVolcanoPoint
from strategist.persistence.repositories.eda_viz_artifact import (
    read_viz_artifact,
    save_viz_artifact,
)
from strategist.platform.errors import ErrorCode, NotFoundError
from strategist.services.conversations.sharing import opened_share
from strategist.services.eda.compute import VolcanoView

MAX_VIZ_POINTS = 4000

__all__ = [
    "MAX_VIZ_POINTS",
    "load_owned_viz_artifact",
    "load_shared_viz_artifact",
    "store_viz_artifact",
    "volcano_points_for_plot",
]


def volcano_points_for_plot(view: VolcanoView) -> list[EdaVolcanoPoint]:
    """Select the capped, retained-first list of points for a volcano plot."""
    ordered = sorted(view.points, key=lambda point: not point.retained)
    return [
        EdaVolcanoPoint.model_validate(point, from_attributes=True)
        for point in ordered[:MAX_VIZ_POINTS]
    ]


def _encode_payload(view: VolcanoView) -> bytes:
    payload = EdaVizArtifactPayload(
        points=volcano_points_for_plot(view),
        retained_up_ids=view.retained_up_ids,
        retained_down_ids=view.retained_down_ids,
    )
    return gzip.compress(
        payload.model_dump_json(by_alias=True).encode("utf-8"),
        compresslevel=6,
    )


def _decode_payload(raw: bytes) -> EdaVizArtifactPayload:
    return EdaVizArtifactPayload.model_validate_json(gzip.decompress(raw))


def _missing_artifact() -> NotFoundError:
    return NotFoundError(
        code=ErrorCode.NOT_FOUND,
        title="Plot data not found",
    )


async def store_viz_artifact(
    *,
    conversation_id: UUID,
    view: VolcanoView,
) -> UUID:
    """Compress and persist one differential expression plot artifact."""
    encoded = _encode_payload(view)
    async with async_session_factory() as session:
        artifact_id = await save_viz_artifact(
            session,
            conversation_id=conversation_id,
            payload=encoded,
        )
        await session.commit()
    return artifact_id


async def load_owned_viz_artifact(
    session: AsyncSession,
    *,
    artifact_id: UUID,
    user_id: UUID,
) -> EdaVizArtifactPayload:
    """Read one plot artifact for the conversation's owner."""
    found = await read_viz_artifact(session, artifact_id=artifact_id)
    if found is None:
        raise _missing_artifact()
    conversation_id, raw = found
    await assert_owner(session, conversation_id, user_id)
    return _decode_payload(raw)


async def load_shared_viz_artifact(
    session: AsyncSession,
    *,
    token: str,
    password: str,
    artifact_id: UUID,
) -> EdaVizArtifactPayload:
    """Read one plot artifact authorized by a shared conversation link."""
    _share, conversation = await opened_share(session, token, password)
    found = await read_viz_artifact(session, artifact_id=artifact_id)
    if found is None:
        raise _missing_artifact()
    conversation_id, raw = found
    if conversation_id != conversation.id:
        raise _missing_artifact()
    return _decode_payload(raw)
