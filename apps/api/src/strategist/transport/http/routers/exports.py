"""The download of an export file, and the export of a thread's result."""

import io
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import RedirectResponse, StreamingResponse

from strategist.platform.security import limiter
from strategist.services.conversations.service import ConversationService
from strategist.services.export import get_export_service
from strategist.services.export.links import ResultAsk
from strategist.transport.http.deps import (
    CurrentUser,
    DBSession,
    require_registered_wdk_identity,
)

router = APIRouter(prefix="/api/v1/exports", tags=["exports"])

# Content types the export service emits (see services/export/service.py).
_DOWNLOAD_RESPONSES: dict[int | str, dict[str, Any]] = {
    200: {
        "description": "Exported file.",
        "content": {
            media_type: {"schema": {"type": "string"}}
            for media_type in (
                "text/csv",
                "text/tab-separated-values",
                "application/json",
                "text/plain",
                "text/markdown",
            )
        },
    }
}


@router.get("/{export_id}", responses=_DOWNLOAD_RESPONSES)
async def download_export(export_id: UUID, user_id: CurrentUser) -> StreamingResponse:
    """Serve a previously generated export file.

    Export IDs are uuid4 tokens with a 10-minute TTL. Requires the
    authenticated user to own the export row.
    """
    svc = get_export_service()
    stored = await svc.get_export(export_id=export_id, user_id=user_id)
    if stored is None:
        raise HTTPException(status_code=404, detail="Export not found or expired")
    return StreamingResponse(
        io.BytesIO(stored.data),
        media_type=stored.content_type,
        headers={"Content-Disposition": f'attachment; filename="{stored.filename}"'},
    )


@router.get(
    "/conversations/{conversation_id:uuid}/result",
    dependencies=[Depends(require_registered_wdk_identity)],
    response_class=RedirectResponse,
    status_code=307,
)
@limiter.limit("30/minute")
async def export_the_result(
    request: Request,
    conversation_id: UUID,
    session: DBSession,
    user_id: CurrentUser,
    ask: Annotated[ResultAsk, Query()],
) -> RedirectResponse:
    del request
    report = await ConversationService(session).export_the_result(
        conversation_id, user_id, ask
    )
    return RedirectResponse(report.url, status_code=307)
