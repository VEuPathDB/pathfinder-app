"""Stage uncommitted in-memory draft handles into the Python sandbox."""

from __future__ import annotations

import csv
import io
from collections.abc import Sequence

from pydantic_ai import ModelRetry, RunContext
from veupathdb_mcp.records import TableRequest
from veupathdb_mcp.wdk import (
    EmptyIdListError,
    IdListRecordType,
    IdListStepCountError,
    counted_id_list,
)

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.tools.standalone._draft_helpers import require_draft
from strategist.ai.tools.standalone._sandbox_tsv_collect import (
    CollectedTsv,
    collect_table_tsv,
)
from strategist.ai.tools.standalone.sandbox_staging import (
    StagedTableResult,
    check_staging_allowed,
    mount_tsv_for_sandbox,
    remaining_file_byte_cap,
    safe_tsv_filename,
)
from strategist.domain.strategy.draft import DraftEntry
from strategist.services.gene_sets.homes import site_kind

MAX_ID_LIST_STAGING = 50_000
_PREVIEW_ROWS = 5


def _draft_ids_tsv(entry: DraftEntry) -> CollectedTsv:
    header = ["gene_id", "gene_name", "product", "organism"]
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter="\t", lineterminator="\n")
    writer.writerow(header)
    previews = ["\t".join(header)]
    sorted_ids = sorted(entry.gene_ids)
    for gene_id in sorted_ids:
        sample = entry.samples_by_id.get(gene_id)
        row = [
            gene_id,
            "" if sample is None or sample.gene_name is None else sample.gene_name,
            "" if sample is None or sample.product is None else sample.product,
            "" if sample is None or sample.organism is None else sample.organism,
        ]
        writer.writerow(row)
        if len(previews) < _PREVIEW_ROWS + 1:
            previews.append("\t".join(cell[:60] for cell in row))
    total = entry.summary.total_count
    truncated = entry.summary.read_to_cap or (
        total is not None and len(sorted_ids) < total
    )
    reason = (
        f"Draft holds {len(sorted_ids):,} of {total:,} records (read cap reached)"
        if truncated and total is not None
        else "Draft hit read cap"
        if truncated
        else None
    )
    return CollectedTsv(
        data=buf.getvalue().encode("utf-8"),
        header=header,
        row_count=len(sorted_ids),
        total_records=total if total is not None else len(sorted_ids),
        truncated=truncated,
        reason=reason,
        previews=previews,
    )


async def _draft_columns_request(
    site_id: str, entry: DraftEntry, columns: list[str]
) -> TableRequest:
    if entry.summary.kind == "leaf" and entry.summary.search_name:
        return TableRequest(
            record_type=entry.summary.record_type,
            search_name=entry.summary.search_name,
            parameters=dict(entry.summary.parameters),
            columns=columns,
        )
    if entry.summary.read_to_cap or len(entry.gene_ids) > MAX_ID_LIST_STAGING:
        msg = (
            f"Draft {entry.summary.handle!r} cannot fetch extra columns directly "
            f"({len(entry.gene_ids):,} cached IDs; cap is {MAX_ID_LIST_STAGING:,}, "
            f"read_to_cap={entry.summary.read_to_cap}). Call commit_strategy first, "
            "then call read_records(wdk_step_id=..., columns=..., to_sandbox=True)."
        )
        raise ModelRetry(msg)
    if not entry.gene_ids:
        msg = f"Draft {entry.summary.handle!r} holds 0 gene IDs to fetch columns for."
        raise ModelRetry(msg)
    record_type: IdListRecordType = (
        "group" if site_kind(site_id) == "orthomcl" else "transcript"
    )
    try:
        dataset = await counted_id_list(
            site_id,
            sorted(entry.gene_ids),
            record_type=record_type,
            strategy_name=f"draft {entry.summary.handle}",
        )
    except (EmptyIdListError, IdListStepCountError) as exc:
        raise ModelRetry(str(exc)) from exc
    return TableRequest(
        record_type=dataset.record_type,
        search_name=dataset.search_name,
        parameters={dataset.param_name: str(dataset.dataset_id)},
        columns=columns,
    )


async def stage_draft_for_sandbox(
    ctx: RunContext[LeadDeps],
    *,
    draft_handle: str,
    columns: Sequence[str] = (),
) -> StagedTableResult:
    """Stage a draft handle's IDs or fetched columns as a TSV inside Python."""
    clean_cols = [c.strip() for c in columns if c.strip()]
    check_staging_allowed(ctx, clean_cols)
    entry = require_draft(ctx.deps.drafts, draft_handle)
    site_id = ctx.deps.site_id
    if not clean_cols:
        collected = _draft_ids_tsv(entry)
    else:
        request = await _draft_columns_request(site_id, entry, clean_cols)
        collected = await collect_table_tsv(
            site_id,
            wdk_step_id=None,
            request=request,
            columns=clean_cols,
            byte_cap=remaining_file_byte_cap(ctx),
        )
    filename = safe_tsv_filename(f"draft_{entry.summary.handle}")
    hint = f"read_records(draft_handle={entry.summary.handle!r}, columns={clean_cols!r}, to_sandbox=True)"
    return await mount_tsv_for_sandbox(
        ctx,
        filename=filename,
        collected=collected,
        source=f"draft:{entry.summary.handle}",
        site_id=site_id,
        rehydrate_hint=hint,
    )
