"""Stage WDK step, standalone search, draft, or genomics tables as sandbox TSV files."""

from __future__ import annotations

import re
from collections.abc import Sequence

from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict
from pydantic_ai import ModelRetry, RunContext
from veupathdb_mcp.records import TableRequest

from strategist.ai.graph.state import StagedTableSpec
from strategist.ai.lead.deps import LeadDeps
from strategist.ai.single.code_execution import (
    MAX_STAGED_COLUMNS,
    MAX_STAGED_FILE_BYTES,
    MAX_STAGED_FILES_PER_TURN,
    MAX_STAGED_TURN_BYTES,
    supports_sandbox_file_uploads,
)
from strategist.ai.tools.standalone._sandbox_tsv_collect import (
    CollectedTsv,
    collect_request_tsv_cached,
    collect_table_tsv,
)
from strategist.platform.model_keys import is_mock_deployment
from strategist.platform.sandbox_files import upload_sandbox_file

_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


class StagedTableResult(CamelModel):
    """Metadata and short preview for a WDK table staged into the Python sandbox."""

    model_config = ConfigDict(frozen=True)

    filename: str
    container_path: str
    row_count: int
    total_records: int
    truncated: bool
    truncation_reason: str | None = None
    byte_size: int
    columns: list[str]
    preview_lines: list[str]
    cached: bool = False
    note: str


def safe_tsv_filename(raw: str) -> str:
    """Normalize a table stem into a safe ``.tsv`` filename."""
    cleaned = _SAFE_NAME_RE.sub("_", raw).strip("._-") or "table"
    return f"{cleaned[:80]}.tsv"


def _container_hint(provider_name: str, file_id: str, filename: str) -> str:
    if provider_name == "openai":
        return f"/mnt/data/{file_id}-{filename}"
    return f"./{filename} (file_id={file_id}; check ./, /files, or /mnt)"


def check_staging_allowed(ctx: RunContext[LeadDeps], columns: Sequence[str]) -> str:
    """Validate staging eligibility and per-turn budgets; return the sandbox model id."""
    model_id = ctx.deps.sandbox_model_id
    if not ctx.deps.state.code_execution_enabled:
        msg = "Code execution is turned off for this conversation; read inline rows instead."
        raise ModelRetry(msg)
    if not is_mock_deployment() and not supports_sandbox_file_uploads(model_id):
        msg = (
            "Full-table staging for Python requires an OpenAI or Anthropic model "
            "(Gemini does not support sandbox file mounts). Ask the researcher to "
            "switch providers or download the CSV."
        )
        raise ModelRetry(msg)
    if any(col.strip() == "*" for col in columns):
        msg = "Do not pass wildcard '*' columns; name up to 100 columns from list_columns."
        raise ModelRetry(msg)
    if len(columns) > MAX_STAGED_COLUMNS:
        msg = f"At most {MAX_STAGED_COLUMNS} columns can be staged per call (got {len(columns)})."
        raise ModelRetry(msg)
    if ctx.deps.sandbox_files_staged >= MAX_STAGED_FILES_PER_TURN:
        msg = (
            f"Reached the per-turn limit of {MAX_STAGED_FILES_PER_TURN} staged sandbox "
            "files. Analyze the files already mounted."
        )
        raise ModelRetry(msg)
    if MAX_STAGED_TURN_BYTES - ctx.deps.sandbox_bytes_staged <= 0:
        msg = (
            f"Reached the per-turn staging budget ({MAX_STAGED_TURN_BYTES // (1024 * 1024)} "
            "MiB). Analyze the files already mounted."
        )
        raise ModelRetry(msg)
    return model_id


def remaining_file_byte_cap(ctx: RunContext[LeadDeps]) -> int:
    """Maximum byte size allowed for the next staged file in this turn."""
    return min(
        MAX_STAGED_FILE_BYTES, MAX_STAGED_TURN_BYTES - ctx.deps.sandbox_bytes_staged
    )


def _cached_result(
    ctx: RunContext[LeadDeps], cache_key: str, columns: Sequence[str]
) -> StagedTableResult | None:
    if not cache_key or cache_key not in ctx.deps.sandbox_staged_cache:
        return None
    filename, path_hint = ctx.deps.sandbox_staged_cache[cache_key].split(
        "|", maxsplit=1
    )
    return StagedTableResult(
        filename=filename,
        container_path=path_hint,
        row_count=0,
        total_records=0,
        truncated=False,
        byte_size=0,
        columns=list(columns),
        preview_lines=[],
        cached=True,
        note="Already staged in this turn; reuse the mounted path above.",
    )


async def mount_tsv_for_sandbox(
    ctx: RunContext[LeadDeps],
    *,
    filename: str,
    collected: CollectedTsv,
    source: str,
    site_id: str,
    rehydrate_hint: str,
    cache_key: str = "",
) -> StagedTableResult:
    """Upload TSV bytes into the active provider sandbox and record cross-turn metadata."""
    model_id = ctx.deps.sandbox_model_id
    mounted = await upload_sandbox_file(
        model_id,
        filename=filename,
        data=collected.data,
        media_type="text/tab-separated-values",
    )
    if mounted is None:
        msg = "Could not mount file in the active provider's Python sandbox."
        raise ModelRetry(msg)

    ctx.deps.sandbox_files.append(mounted)
    ctx.deps.sandbox_bytes_staged += len(collected.data)
    ctx.deps.sandbox_files_staged += 1
    path_hint = _container_hint(mounted.provider_name, mounted.file_id, filename)
    if cache_key:
        ctx.deps.sandbox_staged_cache[cache_key] = f"{filename}|{path_hint}"
    ctx.deps.state.domain.record_staged_table(
        StagedTableSpec(
            filename=filename,
            source=source,
            site_id=site_id,
            columns=list(collected.header),
            row_count=collected.row_count,
            byte_size=len(collected.data),
            truncated=collected.truncated,
            rehydrate_hint=rehydrate_hint,
        )
    )
    note = (
        f"TRUNCATED ({collected.reason}): staged {collected.row_count:,} of "
        f"{collected.total_records:,} records. Do NOT treat sums over this file as complete."
        if collected.truncated
        else f"Staged all {collected.row_count:,} rows ({len(collected.data):,} bytes) "
        f"at {path_hint}. Use pandas.read_csv(..., sep='\\t') and print aggregates or "
        "head(20) only."
    )
    return StagedTableResult(
        filename=filename,
        container_path=path_hint,
        row_count=collected.row_count,
        total_records=collected.total_records,
        truncated=collected.truncated,
        truncation_reason=collected.reason,
        byte_size=len(collected.data),
        columns=list(collected.header),
        preview_lines=list(collected.previews),
        cached=collected.cached,
        note=note,
    )


async def stage_table_for_sandbox(
    ctx: RunContext[LeadDeps],
    *,
    site_id: str,
    wdk_step_id: int | None = None,
    request: TableRequest | None = None,
    columns: Sequence[str] = (),
) -> StagedTableResult:
    """Download a WDK step or standalone table as TSV and mount it mid-turn."""
    clean_cols = [c.strip() for c in columns if c.strip()]
    check_staging_allowed(ctx, clean_cols)
    cache_key = (
        f"step:{site_id}:{wdk_step_id}:{','.join(clean_cols)}"
        if wdk_step_id is not None
        else f"req:{site_id}:{request.record_type}:{request.search_name}:{sorted(request.parameters.items())}:{request.contains}:{','.join(clean_cols)}"
        if request is not None
        else ""
    )
    already = _cached_result(ctx, cache_key, clean_cols)
    if already is not None:
        return already

    byte_cap = remaining_file_byte_cap(ctx)
    if request is not None and wdk_step_id is None:
        collected = await collect_request_tsv_cached(
            site_id, request, clean_cols, byte_cap
        )
        stem = f"{site_id}_{request.record_type}_{request.search_name}"
        hint = (
            f"read_records(request={{recordType={request.record_type!r}, "
            f"searchName={request.search_name!r}, ...}}, site_id={site_id!r}, to_sandbox=True)"
        )
        source = f"request:{request.search_name}"
    else:
        collected = await collect_table_tsv(
            site_id,
            wdk_step_id=wdk_step_id,
            request=request,
            columns=clean_cols,
            byte_cap=byte_cap,
        )
        stem = f"step_{wdk_step_id}" if wdk_step_id is not None else "table"
        hint = f"read_records(wdk_step_id={wdk_step_id}, columns={clean_cols!r}, to_sandbox=True)"
        source = f"step:{wdk_step_id}"

    return await mount_tsv_for_sandbox(
        ctx,
        filename=safe_tsv_filename(stem),
        collected=collected,
        source=source,
        site_id=site_id,
        rehydrate_hint=hint,
        cache_key=cache_key,
    )
