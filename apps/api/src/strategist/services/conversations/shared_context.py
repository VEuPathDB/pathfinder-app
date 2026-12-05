from __future__ import annotations

from collections.abc import Mapping, Sequence
from decimal import Decimal
from typing import Any, Final, Literal
from uuid import NAMESPACE_URL, UUID, uuid5

from assistant_core.platform.pydantic_base import CamelModel
from pydantic import BaseModel, ConfigDict

from strategist.domain.eda_parts import EdaAnalysisState
from strategist.services.conversations.responses import ConversationResponse

CONVERSATION_SHOWN: Final[frozenset[str]] = frozenset(
    {
        "name",
        "title",
        "description",
        "assistant_id",
        "site_id",
        "record_type",
        "steps",
        "root_step_id",
        "is_saved",
        "created_at",
        "updated_at",
        "step_count",
        "estimated_size",
        "strategy_revision",
        "strategy_unreadable",
        "mode",
    }
)
CONVERSATION_CLEARED: Final[Mapping[str, object]] = {
    "wdk_strategy_id": None,
    "wdk_strategy_created_here": False,
    "wdk_url": None,
    "gene_set_id": None,
    "dismissed_at": None,
    "total_tokens": 0,
    "total_cost_usd": Decimal(0),
    "parent_conversation_id": None,
    "parent_message_id": None,
}
STEP_CLEARED: Final[Mapping[str, object]] = {
    "wdk_step_id": None,
    "expanded_strategy_id": None,
}
STUDY_SHOWN: Final[frozenset[str]] = frozenset(
    {
        "site_id",
        "dataset_id",
        "study_id",
        "analysis_id",
        "revision",
        "study_display_name",
        "display_name",
        "num_filters",
        "num_computations",
        "filters",
        "filter_summaries",
        "entity_counts",
        "compute",
        "modification_time",
    }
)
STUDY_CLEARED: Final[Mapping[str, object]] = {
    "analysis_url": None,
    "can_export_rows": False,
}

_ANALYSIS_STATE: Final = "data-eda.analysis-state"


class SharedContext(CamelModel):
    strategy: ConversationResponse
    study: EdaAnalysisState | None


class _Chunk(BaseModel):
    model_config = ConfigDict(extra="ignore")

    type: str = ""


class _StateChunk(BaseModel):
    model_config = ConfigDict(extra="ignore")

    type: Literal["data-eda.analysis-state"]
    data: EdaAnalysisState


def _viewer_id(token: str) -> UUID:
    return uuid5(NAMESPACE_URL, f"strategist:shared:{token}")


def viewer_strategy(
    detail: ConversationResponse, *, token: str
) -> ConversationResponse:
    return detail.model_copy(
        update={
            **CONVERSATION_CLEARED,
            "id": _viewer_id(token),
            "steps": [
                step.model_copy(update=dict(STEP_CLEARED)) for step in detail.steps
            ],
        }
    )


def newest_study(
    chunks: Sequence[Mapping[str, Any]], analysis_id: str
) -> EdaAnalysisState | None:
    states = [
        _StateChunk.model_validate(raw).data
        for raw in chunks
        if _Chunk.model_validate(raw).type == _ANALYSIS_STATE
    ]
    return next(
        (state for state in reversed(states) if state.analysis_id == analysis_id),
        None,
    )


def viewer_study(state: EdaAnalysisState) -> EdaAnalysisState:
    return state.model_copy(update=dict(STUDY_CLEARED))
