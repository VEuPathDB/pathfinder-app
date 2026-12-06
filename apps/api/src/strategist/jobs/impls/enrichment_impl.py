from __future__ import annotations

from typing import Any
from uuid import UUID

from assistant_core.memory.store import MemoryStore
from assistant_core.tasks.progress import TaskProgressEmitter
from veupathdb_mcp.wdk.enrichment import EnrichmentAnalysisType

from strategist.ai.graph.runtime import Context
from strategist.services.enrichment import enrich_step


async def run_enrichment_impl(
    *,
    context: Context,
    task_id: UUID,
    progress: TaskProgressEmitter,
    memory_store: MemoryStore | None,
    wdk_step_id: int,
    analyses: list[EnrichmentAnalysisType],
    organism: str | None,
    step_name: str,
    **_extra: Any,
) -> dict[str, Any]:
    del task_id, memory_store
    await progress.update(
        percent=0.0,
        message="Running the site's enrichment analyses",
        data={"wdk_step_id": wdk_step_id},
    )
    enriched = await enrich_step(
        context.site_id,
        wdk_step_id,
        analyses,
        organism=organism,
        step_name=step_name,
    )
    await progress.update(percent=1.0, message="Enrichment complete", data=None)
    return enriched.model_dump(by_alias=True, mode="json")
