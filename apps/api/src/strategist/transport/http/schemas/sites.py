"""Sites request/response DTOs."""

from assistant_core.platform.pydantic_base import CamelModel


class SiteResponse(CamelModel):
    """VEuPathDB site information, with what this process can reach of it."""

    id: str
    name: str
    display_name: str
    base_url: str
    project_id: str
    is_portal: bool
    site_origin: str
    sign_in_url: str
    page_url: str
    available: bool
    unavailable_reason: str | None = None
    offers_audits: bool
