"""The site a study opens on, and the refusal a study another site publishes gets."""

from __future__ import annotations

from collections.abc import Sequence

from veupathdb.eda import EdaPermissionEntry
from veupathdb.wdk import get_site
from veupathdb_mcp.catalog import sites_publishing
from veupathdb_mcp.embeddings import SemanticIndexUnavailableError

from strategist.platform.errors import AppError, ErrorCode
from strategist.services.record_pages import record_page_url
from strategist.services.site_routes import portal_site_id


class StudyOnAnotherSiteError(AppError):
    """The study is published on another site, so its genes are not this site's."""

    def __init__(self, sentence: str) -> None:
        super().__init__(
            code=ErrorCode.VALIDATION_ERROR,
            title="Study is on another site",
            status=422,
            detail=sentence,
        )


class StudySitesUnreadableError(AppError):
    """The store that knows which sites publish a study did not answer."""

    def __init__(self) -> None:
        super().__init__(
            code=ErrorCode.SERVICE_UNAVAILABLE,
            title="Study sites are unavailable",
            status=503,
            detail=(
                "The sites that publish this study cannot be read now. "
                "Open it again in a moment."
            ),
        )


def _joined(names: Sequence[str], word: str) -> str:
    if len(names) == 1:
        return names[0]
    return f"{', '.join(names[:-1])} {word} {names[-1]}"


def not_here(site_id: str, sites: Sequence[str], *, own: bool) -> str | None:
    """Why a study that ``sites`` publish does not open on ``site_id``, or None.

    The portal opens every study, and the researcher's own study is on its
    site.
    """
    if own or site_id in sites or get_site(site_id).is_portal:
        return None
    names = [get_site(site).name for site in sites]
    return (
        f"This study is on {_joined(names, 'and')}; its genes are not "
        f"{get_site(site_id).name} genes. Ask on {_joined(names, 'or')}."
    )


async def refuse_a_study_another_site_publishes(
    site_id: str, dataset_id: str, *, entry: EdaPermissionEntry
) -> None:
    """Refuse to open a study on a site that does not publish it."""
    if entry.is_user_study or get_site(site_id).is_portal:
        return
    sentence = not_here(site_id, await _publishing(dataset_id), own=False)
    if sentence is not None:
        raise StudyOnAnotherSiteError(sentence)


async def _publishing(dataset_id: str) -> list[str]:
    try:
        published = await sites_publishing([dataset_id])
    except SemanticIndexUnavailableError as exc:
        raise StudySitesUnreadableError from exc
    return published.get(dataset_id, [portal_site_id()])


async def dataset_page_url(
    site_id: str, dataset_id: str, *, entry: EdaPermissionEntry
) -> str | None:
    if entry.is_user_study:
        return None
    sites = await _publishing(dataset_id)
    home = site_id if not_here(site_id, sites, own=False) is None else sites[0]
    return record_page_url(home, "dataset", dataset_id)
