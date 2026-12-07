from __future__ import annotations

from uuid import UUID

from pydantic_ai import RunContext
from pydantic_ai.exceptions import ModelRetry
from veupathdb.eda import EdaPermissionEntry

from strategist.ai.graph.turn_records import ReadRecord
from strategist.ai.lead.deps import LeadDeps
from strategist.domain.eda_thread import ConversationAnalysisView
from strategist.services.eda import EdaStudyDetail
from strategist.services.eda.binding import bound_conversation_analysis
from strategist.services.eda.catalog import (
    UnknownEdaDatasetError,
    get_study_detail_for_dataset,
)
from strategist.services.eda.study_site import dataset_page_url

NO_STUDY_OPEN = (
    "This conversation has no study open. Call open_eda_analysis on the dataset "
    "you want first."
)
FIND_A_DATASET = "Call search_eda_studies to find a real dataset id."


async def open_analysis(ctx: RunContext[LeadDeps]) -> ConversationAnalysisView:
    return await open_analysis_of(ctx.deps.state.conversation_id)


async def open_analysis_of(conversation_id: UUID) -> ConversationAnalysisView:
    bound = await bound_conversation_analysis(conversation_id=conversation_id)
    if bound is None:
        raise ModelRetry(NO_STUDY_OPEN)
    return bound


async def dataset_study(
    site_id: str, dataset_id: str
) -> tuple[EdaPermissionEntry, EdaStudyDetail]:
    try:
        return await get_study_detail_for_dataset(site_id, dataset_id)
    except UnknownEdaDatasetError as exc:
        msg = f"{exc.guidance} {FIND_A_DATASET}"
        raise ModelRetry(msg) from exc


async def record_study_read(
    ctx: RunContext[LeadDeps], dataset_id: str, entry: EdaPermissionEntry
) -> None:
    url = await dataset_page_url(ctx.deps.runtime.site_id, dataset_id, entry=entry)
    if url is not None:
        ctx.deps.turn_markers.record_read(
            ReadRecord(record_id=dataset_id, url=url, product=entry.display_name)
        )


__all__ = [
    "FIND_A_DATASET",
    "NO_STUDY_OPEN",
    "dataset_study",
    "open_analysis",
    "open_analysis_of",
    "record_study_read",
]
