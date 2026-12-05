"""Gene-set list, delete, file and import."""

import re
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import RedirectResponse
from veupathdb.errors import ValidationError

from strategist.platform.security import limiter
from strategist.services.export.links import FileAsk
from strategist.services.export.step_report import export_gene_set_report
from strategist.transport.http.deps import (
    CurrentUser,
    SiteIdQuery,
    require_registered_wdk_identity,
)
from strategist.transport.http.schemas.gene_sets import (
    GeneSetImportRequest,
    GeneSetResponse,
)

from ._shared import gene_set_service, not_found, to_response

router = APIRouter()

_ID_SPLIT_RE = re.compile(r"[\s,;\t]+")


def _parse_gene_id_blob(raw: str) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for tok in _ID_SPLIT_RE.split(raw):
        cleaned = tok.strip().strip('"').strip("'")
        if cleaned == "" or cleaned.lower() == "gene_id":
            continue
        if cleaned in seen:
            continue
        seen.add(cleaned)
        out.append(cleaned)
    return out


@router.get("")
async def list_gene_sets(
    user_id: CurrentUser,
    site_id: SiteIdQuery = None,
) -> list[GeneSetResponse]:
    """List the current user's gene sets; on a site, the sets with genes there."""
    sets = await gene_set_service().list_for_user(user_id, site_id=site_id)
    return [to_response(gs, site_id=site_id) for gs in sets]


@router.delete("/{gene_set_id}")
async def delete_gene_set(
    gene_set_id: str,
    user_id: CurrentUser,
) -> dict[str, bool]:
    """Delete a gene set."""
    try:
        await gene_set_service().delete(user_id, gene_set_id)
    except KeyError as exc:
        raise not_found(exc) from exc
    return {"ok": True}


@router.get(
    "/{gene_set_id}/file",
    dependencies=[Depends(require_registered_wdk_identity)],
    response_class=RedirectResponse,
    status_code=307,
)
@limiter.limit("30/minute")
async def export_gene_set_file(
    request: Request,
    gene_set_id: str,
    user_id: CurrentUser,
    ask: Annotated[FileAsk, Query()],
) -> RedirectResponse:
    del request
    try:
        gs = await gene_set_service().get_for_user(user_id, gene_set_id)
    except KeyError as exc:
        raise not_found(exc) from exc
    report = await export_gene_set_report(
        gs, output_format=ask.format, columns=ask.columns
    )
    return RedirectResponse(report.url, status_code=307)


@router.post("/import", status_code=201)
@limiter.limit("30/minute")
async def import_gene_set(
    request: Request,
    body: GeneSetImportRequest,
    user_id: CurrentUser,
) -> GeneSetResponse:
    """Create a gene set from a raw pasted text blob (CSV/TSV/newline list)."""
    del request
    ids = _parse_gene_id_blob(body.raw_text)
    if len(ids) == 0:
        msg = "No gene IDs parsed from input"
        raise ValidationError(title=msg)
    gs = await gene_set_service().create(
        user_id=user_id,
        name=body.name,
        site_id=body.site_id,
        gene_ids=ids,
        source="paste",
    )
    return to_response(gs)
