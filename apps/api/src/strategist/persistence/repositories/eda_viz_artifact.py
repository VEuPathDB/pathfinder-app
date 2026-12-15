"""Persistence operations for compressed EDA volcano plot artifacts."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from strategist.persistence.models import EdaVizArtifact

__all__ = [
    "copy_viz_artifacts_for_fork",
    "read_viz_artifact",
    "save_viz_artifact",
]


async def save_viz_artifact(
    session: AsyncSession,
    *,
    conversation_id: UUID,
    payload: bytes,
) -> UUID:
    artifact_id = uuid4()
    session.add(
        EdaVizArtifact(
            id=artifact_id,
            conversation_id=conversation_id,
            payload=payload,
        )
    )
    await session.flush()
    return artifact_id


async def read_viz_artifact(
    session: AsyncSession,
    *,
    artifact_id: UUID,
) -> tuple[UUID, bytes] | None:
    row = (
        await session.execute(
            select(EdaVizArtifact.conversation_id, EdaVizArtifact.payload).where(
                EdaVizArtifact.id == artifact_id
            )
        )
    ).one_or_none()
    if row is None:
        return None
    return row[0], row[1]


async def copy_viz_artifacts_for_fork(
    session: AsyncSession,
    *,
    source_conversation_id: UUID,
    target_conversation_id: UUID,
    cutoff: datetime | None,
) -> dict[str, str]:
    """Clone artifacts from source conversation into target up to ``cutoff``."""
    stmt = select(EdaVizArtifact).where(
        EdaVizArtifact.conversation_id == source_conversation_id
    )
    if cutoff is not None:
        stmt = stmt.where(EdaVizArtifact.created_at < cutoff)
    rows = list((await session.scalars(stmt)).all())
    id_map: dict[str, str] = {}
    for row in rows:
        new_id = uuid4()
        id_map[str(row.id)] = str(new_id)
        session.add(
            EdaVizArtifact(
                id=new_id,
                conversation_id=target_conversation_id,
                payload=row.payload,
                created_at=row.created_at,
            )
        )
    if id_map:
        await session.flush()
    return id_map
