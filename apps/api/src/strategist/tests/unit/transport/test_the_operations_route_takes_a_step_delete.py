from __future__ import annotations

from collections.abc import AsyncGenerator, Awaitable, Callable
from datetime import UTC, datetime
from typing import Any, cast
from uuid import UUID, uuid4

import httpx
import pytest
from assistant_core.platform.db import get_db_session
from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from strategist.domain.strategy.operations import DeleteResolution, DeleteStepOp
from strategist.platform.error_handlers import request_validation_handler
from strategist.services.conversations.responses import ConversationResponse
from strategist.services.conversations.service import ConversationService
from strategist.transport.http.deps import get_current_user_with_db_row
from strategist.transport.http.routers.conversations.operations import router

_Handler = Callable[[Request, Exception], Awaitable[Response]]
_USER = uuid4()
_THREAD = uuid4()
_WHEN = datetime(2026, 11, 29, tzinfo=UTC)


def _app(monkeypatch: pytest.MonkeyPatch, applied: list[DeleteStepOp]) -> FastAPI:
    async def _apply(
        _self: ConversationService,
        conversation_id: UUID,
        user_id: UUID,
        *,
        site_id: str,
        op: DeleteStepOp,
    ) -> ConversationResponse:
        applied.append(op)
        return ConversationResponse(
            id=conversation_id,
            name="Thread",
            site_id=site_id,
            record_type=None,
            created_at=_WHEN,
            updated_at=_WHEN,
        )

    async def _session() -> AsyncGenerator[AsyncSession]:
        yield AsyncSession()

    async def _user() -> UUID:
        return _USER

    monkeypatch.setattr(ConversationService, "apply_operation", _apply)
    app = FastAPI()
    app.include_router(router)
    app.add_exception_handler(
        RequestValidationError, cast("_Handler", request_validation_handler)
    )
    app.dependency_overrides[get_db_session] = _session
    app.dependency_overrides[get_current_user_with_db_row] = _user
    return app


async def _post(app: FastAPI, op: dict[str, Any]) -> httpx.Response:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.post(
            f"/api/v1/conversations/{_THREAD}/operations",
            params={"siteId": "plasmodb"},
            json={"op": op},
        )


async def test_a_step_delete_is_applied(monkeypatch: pytest.MonkeyPatch) -> None:
    applied: list[DeleteStepOp] = []

    response = await _post(
        _app(monkeypatch, applied),
        {"kind": "deleteStep", "stepId": "s1", "resolution": "delete-subtree"},
    )

    assert (response.status_code, applied) == (
        200,
        [DeleteStepOp(step_id="s1", resolution=DeleteResolution.DELETE_SUBTREE)],
    )


@pytest.mark.parametrize(
    "op",
    [
        {
            "kind": "addLeaf",
            "step": {"id": "s1", "searchName": "GenesByTaxon"},
            "attach": {"mode": "new-root"},
        },
        {"kind": "updateStepParams", "stepId": "s1", "parameters": {}},
        {"kind": "updateStepMeta", "stepId": "s1", "displayName": "Renamed"},
        {"kind": "updateStrategyMeta", "name": "Renamed"},
        {
            "kind": "wireInput",
            "targetStepId": "s2",
            "slot": "primary",
            "sourceStepId": "s1",
        },
        {
            "kind": "deleteEdge",
            "sourceId": "s1",
            "targetId": "s2",
            "slot": "primary",
            "resolution": "detach",
        },
    ],
    ids=lambda op: str(op["kind"]),
)
async def test_any_other_operation_is_refused(
    monkeypatch: pytest.MonkeyPatch, op: dict[str, Any]
) -> None:
    applied: list[DeleteStepOp] = []

    response = await _post(_app(monkeypatch, applied), op)

    assert (response.status_code, applied) == (422, [])
