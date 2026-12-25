"""Survey and rank JBrowse RNA-seq coverage tracks for an organism."""

from __future__ import annotations

import csv
import io
from typing import Annotated

from assistant_core.graph.tool_summary import with_summary
from pydantic import Field
from pydantic_ai import ModelRetry, RunContext
from pydantic_ai.messages import ToolReturn
from veupathdb.errors import VEuPathDBError
from veupathdb.jbrowse import JBrowseError

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.tools.standalone._sandbox_tsv_collect import CollectedTsv
from strategist.ai.tools.standalone.sandbox_staging import (
    StagedTableResult,
    check_staging_allowed,
    mount_tsv_for_sandbox,
    safe_tsv_filename,
)
from strategist.services.genomics.tracks import (
    TrackSortKey,
    TrackSurveyResult,
    survey_organism_tracks,
)

_MAX_PREVIEW_LINES = 6


def _tracks_tsv(result: TrackSurveyResult) -> CollectedTsv:
    header = [
        "track_label",
        "subtrack_name",
        "mean_depth",
        "bases_covered",
        "max_value",
        "min_value",
        "sum_data",
        "error",
    ]
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter="\t", lineterminator="\n")
    writer.writerow(header)
    previews = ["\t".join(header)]
    for row in result.tracks:
        cells = [
            row.track_label,
            row.subtrack_name,
            "" if row.mean_depth is None else str(row.mean_depth),
            "" if row.bases_covered is None else str(row.bases_covered),
            "" if row.max_value is None else str(row.max_value),
            "" if row.min_value is None else str(row.min_value),
            "" if row.sum_data is None else str(row.sum_data),
            row.error or "",
        ]
        writer.writerow(cells)
        if len(previews) < _MAX_PREVIEW_LINES:
            previews.append("\t".join(cells[:_MAX_PREVIEW_LINES]))
    return CollectedTsv(
        data=buf.getvalue().encode("utf-8"),
        header=header,
        row_count=len(result.tracks),
        total_records=result.total_matching,
        truncated=result.cold_cap_reached or len(result.tracks) < result.total_matching,
        reason=(
            f"Cold summary cap reached ({result.total_subtracks_indexed} indexed)"
            if result.cold_cap_reached
            else f"Showing top {len(result.tracks)} of {result.total_matching} matching tracks"
            if len(result.tracks) < result.total_matching
            else None
        ),
        previews=previews,
    )


async def survey_genomic_tracks(
    ctx: RunContext[LeadDeps],
    organism: Annotated[str, Field(min_length=1)],
    *,
    query: str = "",
    sort_by: TrackSortKey = "mean_depth",
    limit: Annotated[int, Field(ge=1, le=120)] = 30,
    to_sandbox: bool = False,
) -> ToolReturn[TrackSurveyResult | StagedTableResult]:
    """Survey BigWig RNA-seq coverage tracks for an organism on this site.

    Reads BigWig header summaries (mean depth, bases covered, max value), caches
    them per site build, filters by ``query`` substring, and ranks by ``sort_by``.
    Pass ``to_sandbox=True`` to stage the track summary TSV into Python.
    """
    if to_sandbox:
        check_staging_allowed(ctx, ())
    site_id = ctx.deps.site_id
    try:
        result = await survey_organism_tracks(
            site_id,
            organism,
            query=query,
            sort_by=sort_by,
            limit=limit,
        )
    except (JBrowseError, VEuPathDBError, ValueError, OSError) as exc:
        raise ModelRetry(str(exc)) from exc

    if to_sandbox:
        staged = await mount_tsv_for_sandbox(
            ctx,
            filename=safe_tsv_filename(f"tracks_{result.organism_abbrev}"),
            collected=_tracks_tsv(result),
            source=f"tracks:{result.organism_abbrev}",
            site_id=site_id,
            rehydrate_hint=(
                f"survey_genomic_tracks(organism={organism!r}, query={query!r}, "
                f"sort_by={sort_by!r}, limit={limit}, to_sandbox=True)"
            ),
        )
        return with_summary(
            staged,
            action=f"Staged coverage tracks for {result.organism_abbrev}",
            result=f"{staged.row_count} tracks ({staged.byte_size:,} B)",
            ctx=ctx,
            status="warn" if result.cold_cap_reached else "ok",
        )
    return with_summary(
        result,
        action=f"Surveyed coverage tracks for {result.organism_abbrev}",
        result=f"{len(result.tracks)} of {result.total_matching} matching tracks",
        ctx=ctx,
        status="warn"
        if result.cold_cap_reached
        else ("ok" if result.tracks else "empty"),
    )
