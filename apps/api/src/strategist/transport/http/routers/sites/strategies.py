"""The signed-in account's own WDK strategies on one site."""

from assistant_core.platform.pydantic_base import CamelModel
from fastapi import APIRouter, Depends

from strategist.services.strategies.account_strategies import account_strategies
from strategist.transport.http.deps import (
    AvailableSite,
    require_registered_wdk_identity,
)

router = APIRouter(prefix="/api/v1/sites", tags=["sites"])


class WdkStrategyListItem(CamelModel):
    """One strategy a researcher can open, as a picker draws it."""

    wdk_strategy_id: int
    name: str
    estimated_size: int | None = None
    is_saved: bool = False
    # WDK writes a local date-time with no zone, so the newest sorts last.
    last_modified: str = ""
    record_type: str | None = None
    step_count: int = 0
    name_of_first_step: str = ""
    description: str = ""
    is_valid: bool = True


@router.get(
    "/{siteId}/strategies",
    response_model=list[WdkStrategyListItem],
    dependencies=[Depends(require_registered_wdk_identity)],
)
async def list_account_strategies(siteId: AvailableSite) -> list[WdkStrategyListItem]:
    """List the signed-in account's strategies on this site, newest first.

    A strategy the researcher deleted, and a helper strategy this deployment
    wrote into the same account, are not the researcher's to reopen.
    """
    return [
        WdkStrategyListItem(
            wdk_strategy_id=summary.strategy_id,
            name=summary.name,
            estimated_size=summary.estimated_size,
            is_saved=summary.is_saved,
            last_modified=summary.last_modified,
            record_type=summary.record_class_name,
            step_count=summary.leaf_and_transform_step_count,
            name_of_first_step=summary.name_of_first_step,
            description=summary.description,
            is_valid=summary.is_valid,
        )
        for summary in await account_strategies(siteId)
    ]
