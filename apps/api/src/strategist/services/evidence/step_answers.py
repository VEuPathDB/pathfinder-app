from __future__ import annotations

from strategist.services.gene_sets.step_genes import StepIds, first_step_gene_ids


async def ids_the_step_lists(
    site_id: str, wdk_step_id: int, *, listed_at_most: int
) -> StepIds:
    return await first_step_gene_ids(site_id, wdk_step_id, limit=listed_at_most)
