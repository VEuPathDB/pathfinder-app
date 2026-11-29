"""Site sub-routers (catalog, strategies)."""

from fastapi import APIRouter

from strategist.transport.http.routers.sites import (
    catalog,
    strategies,
)

router = APIRouter()
router.include_router(catalog.router)
router.include_router(strategies.router)
