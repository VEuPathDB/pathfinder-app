from __future__ import annotations

from uuid import UUID, uuid4

import pytest
from assistant_core.platform.context import user_id_ctx
from assistant_core.platform.db import async_session_factory

from strategist.persistence.models import User
from strategist.services.export.service import ExportService
from strategist.services.gene_sets.types import GeneSet


@pytest.mark.asyncio
async def test_store_and_retrieve_postgres_export(
    db_cleaner: None, patch_app_db_engine: None
) -> None:
    del db_cleaner, patch_app_db_engine
    user_id = uuid4()
    async with async_session_factory() as session:
        session.add(User(id=user_id))
        await session.commit()

    svc = ExportService(session_factory=async_session_factory)
    export_id = await svc.store(
        user_id=user_id,
        filename="out.tsv",
        content_type="text/tab-separated-values",
        data=b"col1\tcol2\nx\ty\n",
    )
    fetched = await svc.get_export(export_id=export_id, user_id=user_id)
    assert fetched is not None
    assert fetched.filename == "out.tsv"
    assert fetched.data == b"col1\tcol2\nx\ty\n"


async def test_an_export_links_under_the_strategist_path(
    db_cleaner: None,
    patch_app_db_engine: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    del db_cleaner, patch_app_db_engine
    user_id = uuid4()
    async with async_session_factory() as session:
        session.add(User(id=user_id))
        await session.commit()

    acting = user_id_ctx.set(user_id)
    try:
        result = await ExportService(session_factory=async_session_factory).export_json(
            {"genes": ["PF3D7_0102200"]}, "kinases"
        )
    finally:
        user_id_ctx.reset(acting)

    assert result.url == (f"/strategist/api/v1/exports/{result.export_id}")


async def test_a_gene_set_exports_its_ids_as_a_tsv(
    db_cleaner: None, patch_app_db_engine: None
) -> None:
    del db_cleaner, patch_app_db_engine
    user_id = uuid4()
    async with async_session_factory() as session:
        session.add(User(id=user_id))
        await session.commit()
    gene_set = GeneSet(
        id="gs1",
        name="kinases",
        site_id="plasmodb",
        gene_ids=["PF3D7_0102200", "PF3D7_1133400"],
        source="paste",
    )
    svc = ExportService(session_factory=async_session_factory)

    acting = user_id_ctx.set(user_id)
    try:
        result = await svc.export_gene_set(gene_set, "tsv")
    finally:
        user_id_ctx.reset(acting)
    fetched = await svc.get_export(export_id=UUID(result.export_id), user_id=user_id)

    assert (result.filename, result.content_type) == (
        "kinases.tsv",
        "text/tab-separated-values",
    )
    assert fetched is not None
    assert fetched.data == b"gene_id\nPF3D7_0102200\nPF3D7_1133400\n"
