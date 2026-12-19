"""Stage WDK step or standalone search tables as ephemeral sandbox TSV files."""

from __future__ import annotations

import asyncio
import csv
import io
import re
from collections.abc import Sequence
from typing import Any

from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict
from pydantic_ai import ModelRetry, RunContext
from veupathdb import strip_html_tags
from veupathdb.wdk import WDKAnswer, get_strategy_api, get_wdk_client
from veupathdb_mcp.records import TableRequest

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.single.code_execution import (
    MAX_STAGED_COLUMNS,
    MAX_STAGED_FILE_BYTES,
    MAX_STAGED_FILES_PER_TURN,
    MAX_STAGED_ROWS,
    MAX_STAGED_TURN_BYTES,
    supports_sandbox_file_uploads,
)
from strategist.platform.model_keys import is_mock_deployment
from strategist.platform.sandbox_files import upload_sandbox_file

_PAGE_SIZE = 1_000
_PREVIEW_ROWS = 5
_DOWNLOAD_SEMAPHORE = asyncio.Semaphore(2)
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


def _safe_filename(raw: str) -> str:
    cleaned = _SAFE_NAME_RE.sub("_", raw).strip("._-") or "table"
    return f"{cleaned[:80]}.tsv"


def _cell_text(raw: object) -> str:
    if raw is None:
        return ""
    return strip_html_tags(str(raw)).replace("\r", " ").replace("\n", " ").strip()


def _container_hint(provider_name: str, file_id: str, filename: str) -> str:
    if provider_name == "openai":
        return f"/mnt/data/{file_id}-{filename}"
    return f"./{filename} (file_id={file_id}; check ./, /files, or /mnt)"


def _check_staging_allowed(ctx: RunContext[LeadDeps], columns: Sequence[str]) -> str:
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
    remaining = MAX_STAGED_TURN_BYTES - ctx.deps.sandbox_bytes_staged
    if remaining <= 0:
        msg = (
            f"Reached the per-turn staging budget ({MAX_STAGED_TURN_BYTES // (1024 * 1024)} "
            "MiB). Analyze the files already mounted."
        )
        raise ModelRetry(msg)
    return model_id


async def _fetch_page(
    site_id: str,
    *,
    wdk_step_id: int | None,
    request: TableRequest | None,
    columns: list[str],
    offset: int,
) -> WDKAnswer:
    pagination = {"offset": offset, "numRecords": _PAGE_SIZE}
    if wdk_step_id is not None:
        api = get_strategy_api(site_id)
        return await api.get_step_records(
            wdk_step_id,
            attributes=columns or None,
            pagination=pagination,
        )
    if request is None:
        msg = "Pass either wdk_step_id or request to stage a table."
        raise ModelRetry(msg)
    report_config: dict[str, object] = {"pagination": pagination}
    if columns:
        report_config["attributes"] = columns
    raw = await get_wdk_client(site_id).post(
        f"/record-types/{request.record_type}/searches/{request.search_name}/reports/standard",
        json={
            "searchConfig": {"parameters": request.parameters},
            "reportConfig": report_config,
        },
        idempotent=True,
    )
    return WDKAnswer.model_validate(raw)


def _write_rows_tsv(
    buf: io.StringIO,
    writer: Any,
    answer: WDKAnswer,
    header: list[str],
    *,
    contains: str | None,
    byte_cap: int,
    row_count: int,
) -> tuple[int, bool, str | None, list[str]]:
    needle = contains.casefold().strip() if contains else ""
    previews: list[str] = []
    truncated = False
    reason: str | None = None
    for rec in answer.records:
        key_val = "/".join(item.value for item in rec.id)
        row = [key_val, *(_cell_text(rec.attributes.get(col)) for col in header[1:])]
        if needle and not any(needle in cell.casefold() for cell in row):
            continue
        if row_count >= MAX_STAGED_ROWS:
            truncated = True
            reason = f"Reached {MAX_STAGED_ROWS:,}-row safety cap"
            break
        row_buf = io.StringIO()
        csv.writer(row_buf, delimiter="\t", lineterminator="\n").writerow(row)
        encoded_len = len(row_buf.getvalue().encode("utf-8"))
        if buf.tell() + encoded_len > byte_cap:
            truncated = True
            reason = f"Reached {byte_cap // (1024 * 1024)} MiB file size cap"
            break
        writer.writerow(row)
        row_count += 1
        if len(previews) < _PREVIEW_ROWS:
            previews.append("\t".join(cell[:60] for cell in row))
    return row_count, truncated, reason, previews


async def _collect_tsv(
    site_id: str,
    *,
    wdk_step_id: int | None,
    request: TableRequest | None,
    columns: list[str],
    byte_cap: int,
) -> tuple[bytes, list[str], int, int, bool, str | None, list[str]]:
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter="\t", lineterminator="\n")
    header: list[str] = []
    previews: list[str] = []
    row_count = 0
    total_records = 0
    truncated = False
    reason: str | None = None
    offset = 0
    contains = request.contains if request is not None else None
    async with _DOWNLOAD_SEMAPHORE:
        while True:
            answer = await _fetch_page(
                site_id,
                wdk_step_id=wdk_step_id,
                request=request,
                columns=columns,
                offset=offset,
            )
            if offset == 0:
                total_records = answer.meta.total_count or len(answer.records)
                cols = columns or (
                    sorted(answer.records[0].attributes.keys())
                    if answer.records
                    else []
                )
                if answer.records and not cols:
                    msg = (
                        "No metadata columns were returned because columns was omitted. "
                        "Call list_columns first and pass explicit column names."
                    )
                    raise ModelRetry(msg)
                header = ["record_id", *cols]
                writer.writerow(header)
                previews.append("\t".join(header))
            if not answer.records:
                break
            row_count, truncated, reason, page_previews = _write_rows_tsv(
                buf,
                writer,
                answer,
                header,
                contains=contains,
                byte_cap=byte_cap,
                row_count=row_count,
            )
            if len(previews) < _PREVIEW_ROWS + 1:
                previews.extend(page_previews[: (_PREVIEW_ROWS + 1) - len(previews)])
            offset += len(answer.records)
            if truncated or offset >= total_records or len(answer.records) < _PAGE_SIZE:
                break
    data = buf.getvalue().encode("utf-8")
    return data, header, row_count, total_records, truncated, reason, previews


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
    model_id = _check_staging_allowed(ctx, clean_cols)
    cache_key = (
        f"step:{site_id}:{wdk_step_id}:{','.join(clean_cols)}"
        if wdk_step_id is not None
        else f"req:{site_id}:{request.record_type}:{request.search_name}:{sorted(request.parameters.items())}:{request.contains}:{','.join(clean_cols)}"
        if request is not None
        else ""
    )
    if cache_key and cache_key in ctx.deps.sandbox_staged_cache:
        existing_msg = ctx.deps.sandbox_staged_cache[cache_key]
        return StagedTableResult(
            filename=existing_msg.split("|", maxsplit=1)[0],
            container_path=existing_msg.split("|", maxsplit=1)[1],
            row_count=0,
            total_records=0,
            truncated=False,
            byte_size=0,
            columns=clean_cols,
            preview_lines=[],
            cached=True,
            note="Already staged in this turn; reuse the mounted path above.",
        )

    remaining = MAX_STAGED_TURN_BYTES - ctx.deps.sandbox_bytes_staged
    byte_cap = min(MAX_STAGED_FILE_BYTES, remaining)
    (
        data,
        header,
        row_count,
        total_records,
        truncated,
        reason,
        previews,
    ) = await _collect_tsv(
        site_id,
        wdk_step_id=wdk_step_id,
        request=request,
        columns=clean_cols,
        byte_cap=byte_cap,
    )
    stem = (
        f"step_{wdk_step_id}"
        if wdk_step_id is not None
        else f"{site_id}_{request.record_type}_{request.search_name}"
        if request is not None
        else "table"
    )
    filename = _safe_filename(stem)
    mounted = await upload_sandbox_file(
        model_id,
        filename=filename,
        data=data,
        media_type="text/tab-separated-values",
    )
    if mounted is None:
        msg = "Could not mount file in the active provider's Python sandbox."
        raise ModelRetry(msg)

    ctx.deps.sandbox_files.append(mounted)
    ctx.deps.sandbox_bytes_staged += len(data)
    ctx.deps.sandbox_files_staged += 1
    path_hint = _container_hint(mounted.provider_name, mounted.file_id, filename)
    if cache_key:
        ctx.deps.sandbox_staged_cache[cache_key] = f"{filename}|{path_hint}"
    note = (
        f"TRUNCATED ({reason}): staged {row_count:,} of {total_records:,} records. "
        "Do NOT treat sums over this file as complete."
        if truncated
        else f"Staged all {row_count:,} rows ({len(data):,} bytes) at {path_hint}. "
        "Use pandas.read_csv(..., sep='\\t') and print aggregates or head(20) only."
    )
    return StagedTableResult(
        filename=filename,
        container_path=path_hint,
        row_count=row_count,
        total_records=total_records,
        truncated=truncated,
        truncation_reason=reason,
        byte_size=len(data),
        columns=header,
        preview_lines=previews,
        note=note,
    )
