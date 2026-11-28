"""The researcher's upload each criterion of a spec runs on: the one its
user-dataset parameter binds, or the one whose study its analysis reads."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from assistant_core.platform.logging import get_logger
from veupathdb.errors import VEuPathDBError
from veupathdb.wdk import WDKSearch, eda_dataset_id

from strategist.domain.strategy.data_marks import bound_upload_ids
from strategist.domain.strategy.operational_spec import OperationalSpec
from strategist.domain.unread import Unread
from strategist.services.site_errors import site_words
from strategist.services.strategies.user_dataset_searches import (
    OwnedUpload,
    dataset_parameter,
    owned_uploads,
)

logger = get_logger(__name__)


def upload_params_of(searches: Mapping[str, WDKSearch]) -> dict[str, str]:
    return {
        name: parameter.name
        for name, search in searches.items()
        if (parameter := dataset_parameter(search)) is not None
    }


def uploads_run_on(
    spec: OperationalSpec,
    searches: Mapping[str, WDKSearch],
    uploads: Sequence[OwnedUpload],
) -> dict[str, OwnedUpload]:
    """Each upload a criterion of the spec runs on, by the id the criterion
    binds. A gene list is bound by its VDI id, an EDA upload by its study."""
    named = {
        upload_id: upload
        for upload in uploads
        for upload_id in (upload.vdi_id, eda_dataset_id(upload.vdi_id))
    }
    params = upload_params_of(searches)
    return {
        upload_id: named[upload_id]
        for criterion in spec.criteria
        for upload_id in bound_upload_ids(criterion, params)
        if upload_id in named
    }


async def uploads_the_specs_run_on(
    site_id: str,
    specs: Sequence[OperationalSpec | None],
    sheets: Mapping[str, WDKSearch],
) -> dict[str, OwnedUpload | Unread]:
    """Each upload a criterion reads, by its id, with the uploads read once from
    the site under the researcher's token. A listing the site does not answer
    leaves each upload a criterion binds unread."""
    held = [spec for spec in specs if spec is not None]
    params = upload_params_of(sheets)
    bound = [
        upload_id
        for spec in held
        for c in spec.criteria
        for upload_id in bound_upload_ids(c, params)
    ]
    if not bound:
        return {}
    try:
        uploads = await owned_uploads(site_id)
    except (VEuPathDBError, OSError) as exc:
        logger.warning("uploads unreadable", site_id=site_id, error=str(exc))
        unread = Unread(reason=f"your uploads were not read: {site_words(exc)}")
        return dict.fromkeys(bound, unread)
    found: dict[str, OwnedUpload | Unread] = {}
    for spec in held:
        found |= uploads_run_on(spec, sheets, uploads)
    return found


__all__ = ["upload_params_of", "uploads_run_on", "uploads_the_specs_run_on"]
