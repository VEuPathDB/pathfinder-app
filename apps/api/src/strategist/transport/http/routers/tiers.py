"""Tiers endpoint - exposes tier preset registry to the frontend."""

from assistant_core.platform.pydantic_base import CamelModel
from assistant_core.platform.types import ModelProvider, TierName
from fastapi import APIRouter
from pydantic import Field

from strategist.platform.tiers import (
    OWN_KEY_TIER_PRESETS,
    TIER_PRESETS,
    PlanExecutePair,
    TierPreset,
    plan_execute_pairs,
)


class TierListResponse(CamelModel):
    """Response for GET /api/v1/tiers."""

    presets: dict[str, dict[ModelProvider, dict[TierName, TierPreset]]]
    own_key_presets: dict[str, dict[ModelProvider, dict[TierName, TierPreset]]]
    plan_execute_pairs: dict[ModelProvider, PlanExecutePair] = Field(
        default_factory=dict
    )
    own_key_plan_execute_pairs: dict[ModelProvider, PlanExecutePair] = Field(
        default_factory=dict
    )


router = APIRouter(prefix="/api/v1", tags=["tiers"])


@router.get("/tiers")
async def list_tiers() -> TierListResponse:
    """Return tier presets grouped by assistant, then by provider: the ones
    the deployment pays for, and the ones a researcher's own key runs."""
    return TierListResponse(
        presets=TIER_PRESETS,
        own_key_presets=OWN_KEY_TIER_PRESETS,
        plan_execute_pairs=plan_execute_pairs(),
        own_key_plan_execute_pairs=plan_execute_pairs(own_key=True),
    )
