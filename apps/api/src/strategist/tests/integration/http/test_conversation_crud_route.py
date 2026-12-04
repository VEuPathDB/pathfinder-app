from __future__ import annotations

from collections.abc import AsyncGenerator
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from strategist.persistence.models import ConversationStrategy, User
from strategist.platform.config import get_settings
from strategist.platform.security import create_user_token

pytestmark = pytest.mark.usefixtures("site_login_names_the_user")


_AST = {
    "recordType": "transcript",
    "root": {
        "id": "root",
        "searchName": "GenesByTaxon",
        "parameters": {"organism": {"type": "string", "value": "Plasmodium"}},
    },
}


@pytest.fixture
async def db_session(
    session_maker: async_sessionmaker[AsyncSession],
    db_cleaner: None,
) -> AsyncGenerator[AsyncSession]:
    del db_cleaner
    async with session_maker() as session:
        yield session


@pytest.fixture
async def seed_user(db_session: AsyncSession) -> User:
    user = User(id=uuid4())
    db_session.add(user)
    await db_session.flush()
    await db_session.commit()
    return user


def _client_for(app: FastAPI, user_id: UUID) -> httpx.AsyncClient:
    transport = httpx.ASGITransport(app=app)
    client = httpx.AsyncClient(
        transport=transport,
        base_url="http://test",
        headers={"X-Requested-With": "XMLHttpRequest"},
    )
    client.cookies.set("Authorization", create_user_token(user_id))
    return client


@pytest.fixture
async def api_client(
    app: FastAPI,
    patch_app_db_engine: None,
    seed_user: User,
) -> AsyncGenerator[httpx.AsyncClient]:
    del patch_app_db_engine
    async with _client_for(app, seed_user.id) as client:
        yield client


async def test_conversation_crud_lifecycle(api_client: httpx.AsyncClient) -> None:
    created = await api_client.post(
        "/api/v1/conversations",
        json={"name": "Kinase strategy", "siteId": "plasmodb", "strategyAst": _AST},
    )
    assert created.status_code == 201, created.text
    body = created.json()
    conv_id = body["id"]
    UUID(conv_id)
    assert body["name"] == "Kinase strategy"
    assert body["siteId"] == "plasmodb"
    assert body["isSaved"] is False

    listed = await api_client.get(
        "/api/v1/conversations", params={"siteId": "plasmodb"}
    )
    assert listed.status_code == 200
    assert conv_id in [c["id"] for c in listed.json()]

    got = await api_client.get(f"/api/v1/conversations/{conv_id}")
    assert got.status_code == 200
    assert got.json()["name"] == "Kinase strategy"

    ast = await api_client.get(f"/api/v1/conversations/{conv_id}/ast")
    assert ast.status_code == 200
    assert ast.json()["root"]["searchName"] == "GenesByTaxon"

    patched = await api_client.patch(
        f"/api/v1/conversations/{conv_id}",
        json={"name": "Renamed kinases", "isSaved": True},
    )
    assert patched.status_code == 200
    patched_body = patched.json()
    assert patched_body["name"] == "Renamed kinases"
    assert patched_body["isSaved"] is True

    deleted = await api_client.delete(f"/api/v1/conversations/{conv_id}")
    assert deleted.status_code == 204

    after = await api_client.get("/api/v1/conversations", params={"siteId": "plasmodb"})
    assert conv_id not in [c["id"] for c in after.json()]


async def test_a_created_conversation_runs_the_build_agent_of_its_creation(
    api_client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "build_agent", "single")
    created = await api_client.post(
        "/api/v1/conversations",
        json={"name": "Kinases", "siteId": "plasmodb", "strategyAst": _AST},
    )
    monkeypatch.setattr(get_settings(), "build_agent", "pipeline")
    got = await api_client.get(f"/api/v1/conversations/{created.json()['id']}")
    assert (created.json()["buildAgent"], got.json()["buildAgent"]) == (
        "single",
        "single",
    )


async def test_other_user_cannot_read_conversation(
    app: FastAPI,
    patch_app_db_engine: None,
    api_client: httpx.AsyncClient,
    db_session: AsyncSession,
) -> None:
    del patch_app_db_engine
    created = await api_client.post(
        "/api/v1/conversations",
        json={"name": "Private", "siteId": "plasmodb", "strategyAst": _AST},
    )
    conv_id = created.json()["id"]

    other = User(id=uuid4())
    db_session.add(other)
    await db_session.flush()
    await db_session.commit()

    async with _client_for(app, other.id) as intruder:
        resp = await intruder.get(f"/api/v1/conversations/{conv_id}")
    assert resp.status_code == 403
    assert resp.json()["code"] == "FORBIDDEN"


async def _link_to_wdk(api_client: httpx.AsyncClient, name: str, wdk_id: int) -> str:
    created = await api_client.post(
        "/api/v1/conversations",
        json={"name": name, "siteId": "plasmodb", "strategyAst": _AST},
    )
    conv_id = str(created.json()["id"])
    linked = await api_client.patch(
        f"/api/v1/conversations/{conv_id}", json={"wdkStrategyId": wdk_id}
    )
    assert linked.status_code == 200, linked.text
    return conv_id


async def test_delete_without_the_flag_moves_a_linked_conversation_to_dismissed(
    api_client: httpx.AsyncClient,
) -> None:
    """A delete without ``deleteFromWdk`` keeps the row and the site strategy."""
    conv_id = await _link_to_wdk(api_client, "Linked kinases", 330659663)

    deleted = await api_client.delete(f"/api/v1/conversations/{conv_id}")

    assert deleted.status_code == 204
    dismissed = await api_client.get(
        "/api/v1/conversations/dismissed", params={"siteId": "plasmodb"}
    )
    assert [c["id"] for c in dismissed.json()] == [conv_id]


async def test_delete_from_wdk_reaches_the_service_through_the_query_flag(
    api_client: httpx.AsyncClient,
    db_session: AsyncSession,
) -> None:
    """``deleteFromWdk=true`` runs the site-delete path, which refuses a used strategy."""
    saved_id = await _link_to_wdk(api_client, "Saved kinases", 330659664)
    consumer_id = await _link_to_wdk(api_client, "Consumer", 330659665)
    stored = await db_session.get(ConversationStrategy, UUID(consumer_id))
    assert stored is not None
    stored.imported_saved_strategy_ids = [330659664]
    await db_session.commit()

    refused = await api_client.delete(
        f"/api/v1/conversations/{saved_id}", params={"deleteFromWdk": "true"}
    )

    assert refused.status_code == 422, refused.text
    assert refused.json()["detail"] == (
        "1 other conversation(s) import this saved strategy: Consumer"
    )
    listed = await api_client.get(
        "/api/v1/conversations", params={"siteId": "plasmodb"}
    )
    assert saved_id in [c["id"] for c in listed.json()]


async def test_a_second_delete_removes_a_recently_deleted_conversation(
    api_client: httpx.AsyncClient,
) -> None:
    """Delete permanently removes the row and leaves the site strategy alone."""
    conv_id = await _link_to_wdk(api_client, "Linked kinases", 330659666)
    first = await api_client.delete(f"/api/v1/conversations/{conv_id}")
    assert first.status_code == 204

    second = await api_client.delete(f"/api/v1/conversations/{conv_id}")

    assert second.status_code == 204
    dismissed = await api_client.get(
        "/api/v1/conversations/dismissed", params={"siteId": "plasmodb"}
    )
    assert dismissed.json() == []
    gone = await api_client.get(f"/api/v1/conversations/{conv_id}")
    assert gone.status_code == 404


async def test_a_patch_cannot_write_the_tree(api_client: httpx.AsyncClient) -> None:
    created = await api_client.post(
        "/api/v1/conversations",
        json={"name": "Kinase strategy", "siteId": "plasmodb", "strategyAst": _AST},
    )
    conv_id = created.json()["id"]
    other = {
        "recordType": "transcript",
        "root": {"id": "other", "searchName": "GenesByText", "parameters": {}},
    }

    patched = await api_client.patch(
        f"/api/v1/conversations/{conv_id}",
        json={"name": "Renamed kinases", "strategyAst": other},
    )

    assert patched.status_code == 200
    assert patched.json()["name"] == "Renamed kinases"
    ast = await api_client.get(f"/api/v1/conversations/{conv_id}/ast")
    assert ast.json()["root"]["searchName"] == "GenesByTaxon"


async def test_a_null_in_a_patch_leaves_its_field_as_it_was(
    api_client: httpx.AsyncClient,
) -> None:
    created = await api_client.post(
        "/api/v1/conversations",
        json={"name": "Kinase strategy", "siteId": "plasmodb", "strategyAst": _AST},
    )
    conv_id = created.json()["id"]
    marked = await api_client.patch(
        f"/api/v1/conversations/{conv_id}", json={"isSaved": True}
    )
    assert marked.status_code == 200, marked.text

    patched = await api_client.patch(
        f"/api/v1/conversations/{conv_id}", json={"name": None, "isSaved": None}
    )

    assert patched.status_code == 200, patched.text
    assert (patched.json()["name"], patched.json()["isSaved"]) == (
        "Kinase strategy",
        True,
    )
    got = await api_client.get(f"/api/v1/conversations/{conv_id}")
    assert (got.json()["name"], got.json()["isSaved"]) == ("Kinase strategy", True)
