from __future__ import annotations

from typing import Final

from sqlalchemy.ext.asyncio import AsyncEngine
from veupathdb_mcp.catalog import settle_catalog_tasks
from veupathdb_mcp.embeddings import EmbeddingVector
from veupathdb_mcp.migrate import OWNED_TABLES

CATALOG_WRITES: Final = tuple(
    name for name in OWNED_TABLES if name != EmbeddingVector.__tablename__
)


async def clear_catalog_writes(engine: AsyncEngine) -> None:
    await settle_catalog_tasks()
    async with engine.begin() as conn:
        await conn.exec_driver_sql(f"TRUNCATE TABLE {', '.join(CATALOG_WRITES)}")
