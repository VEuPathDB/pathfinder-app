from __future__ import annotations

import pytest
from fastapi import FastAPI
from pydantic import TypeAdapter, ValidationError

from strategist.main import create_app
from strategist.tests._support.routes import api_routes
from strategist.transport.http.schemas.eda import ConversationEdaPatchRequest

_GONE = [
    ("POST", "/api/v1/conversations/step-counts"),
    (
        "GET",
        "/api/v1/conversations/{conversation_id:uuid}/strategy/steps/{step_id}/records",
    ),
    ("POST", "/api/v1/conversations/{conversation_id:uuid}/insert-saved"),
    ("GET", "/api/v1/sites/{siteId}/record-types"),
    ("GET", "/api/v1/sites/{siteId}/searches"),
    ("POST", "/api/v1/sites/{siteId}/datasets"),
    ("POST", "/api/v1/sites/{siteId}/searches/{recordType}/{searchName}/validate"),
    ("POST", "/api/v1/sites/{siteId}/searches/{recordType}/{searchName}/param-specs"),
    (
        "POST",
        (
            "/api/v1/sites/{siteId}/searches/{recordType}/{searchName}"
            "/refreshed-dependent-params"
        ),
    ),
]

_KEPT = [
    ("GET", "/api/v1/sites"),
    ("POST", "/api/v1/conversations/{strategyId:uuid}/operations"),
    ("POST", "/api/v1/conversations/{strategyId:uuid}/refresh-counts"),
    ("POST", "/api/v1/conversations/{conversation_id:uuid}/save-substrategy"),
    ("PATCH", "/api/v1/conversations/{conversation_id}/eda"),
]


@pytest.fixture(scope="module")
def served() -> set[tuple[str, str]]:
    app: FastAPI = create_app(include_dev_routes=False)
    return {pair for route in api_routes(app.routes) for pair in route.pairs}


@pytest.mark.parametrize("route", _GONE, ids=lambda r: f"{r[0]} {r[1]}")
def test_the_route_is_not_served(
    served: set[tuple[str, str]], route: tuple[str, str]
) -> None:
    assert [pair for pair in served if pair == route] == []


@pytest.mark.parametrize("route", _KEPT, ids=lambda r: f"{r[0]} {r[1]}")
def test_the_route_is_still_served(
    served: set[tuple[str, str]], route: tuple[str, str]
) -> None:
    assert [pair for pair in served if pair == route] == [route]


def test_the_eda_patch_takes_no_export() -> None:
    with pytest.raises(ValidationError):
        TypeAdapter(ConversationEdaPatchRequest).validate_python(
            {"action": "export-step", "source": "volcano"}
        )
