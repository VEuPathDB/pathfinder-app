"""The site listing endpoint."""

from fastapi import APIRouter
from veupathdb_mcp import catalog

from strategist.domain.audit.offered import offers_audits
from strategist.platform.readiness import get_readiness
from strategist.services.site_pages import sign_in_url, strategist_page_url
from strategist.transport.http.schemas import SiteResponse

router = APIRouter(prefix="/api/v1/sites", tags=["sites"])


def _availability(site_id: str) -> tuple[bool, str | None]:
    """Whether the site's catalog is loaded, and why it is not."""
    reason = get_readiness().catalog_unavailable_reason(site_id)
    return reason is None, reason


@router.get("", response_model=list[SiteResponse])
async def list_sites() -> list[SiteResponse]:
    """List every VEuPathDB site, and say which ones answer."""
    sites = await catalog.list_sites()
    responses: list[SiteResponse] = []
    for s in sites:
        available, reason = _availability(s.id)
        responses.append(
            SiteResponse.model_validate(
                {
                    "id": s.id,
                    "name": s.name,
                    "displayName": s.display_name,
                    "baseUrl": s.base_url,
                    "projectId": s.project_id,
                    "isPortal": s.is_portal,
                    "siteOrigin": s.site_origin,
                    "signInUrl": sign_in_url(s),
                    "pageUrl": strategist_page_url(s),
                    "available": available,
                    "offersAudits": offers_audits(s.base_url),
                    "unavailableReason": reason,
                }
            )
        )
    return responses
