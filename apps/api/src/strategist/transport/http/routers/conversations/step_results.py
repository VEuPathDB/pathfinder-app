"""HTTP endpoints serving paginated step results and genomic locus coordinates."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Request

from strategist.platform.security import limiter
from strategist.services.conversations.step_genome import (
    StepGenomeViewResponse,
    read_step_genome_view,
)
from strategist.services.conversations.step_results import (
    StepResultsQuery,
    StepResultsResponse,
    read_step_results,
)
from strategist.transport.http.deps import CurrentUser, DBSession

router = APIRouter(prefix="/api/v1/conversations", tags=["conversations"])


@router.get(
    "/{conversation_id:uuid}/step-results",
    response_model=StepResultsResponse,
)
@limiter.limit("30/minute")
async def get_step_results(
    request: Request,
    conversation_id: UUID,
    session: DBSession,
    user_id: CurrentUser,
    query: Annotated[StepResultsQuery, Query()],
) -> StepResultsResponse:
    del request
    return await read_step_results(
        session,
        conversation_id,
        user_id,
        query,
    )


@router.get(
    "/{conversation_id:uuid}/genome-view",
    response_model=StepGenomeViewResponse,
)
@limiter.limit("30/minute")
async def get_step_genome_view(
    request: Request,
    conversation_id: UUID,
    session: DBSession,
    user_id: CurrentUser,
    step: Annotated[int | None, Query()] = None,
) -> StepGenomeViewResponse:
    del request
    return await read_step_genome_view(
        session,
        conversation_id,
        user_id,
        step=step,
    )
