"""Paginate WDK step or standalone search reports into TSV bytes with build-keyed caching."""

from __future__ import annotations

import asyncio
import csv
import io
import json
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict, Field
from pydantic_ai import ModelRetry
from veupathdb import strip_html_tags
from veupathdb.domain.parameters import StringValue
from veupathdb.wdk import WDKAnswer, get_strategy_api, get_wdk_client
from veupathdb_mcp.records import TableRequest

from strategist.ai.single.code_execution import MAX_STAGED_ROWS
from strategist.services.wdk_answer_cache import (
    is_cacheable_search,
    is_wdk_cache_configured,
    read_cached_bytes,
    write_cached_bytes,
)

_PAGE_SIZE = 1_000
_PREVIEW_ROWS = 5
_TSV_CACHE_SCHEMA = "sandbox-tsv-v1"
_DOWNLOAD_SEMAPHORE = asyncio.Semaphore(2)


class _CachedTsvEnvelope(CamelModel):
    """Serialized TSV table stored in the build-keyed WDK answer cache."""

    model_config = ConfigDict(frozen=True)

    header: list[str] = Field(default_factory=list)
    row_count: int
    total_records: int
    truncated: bool
    reason: str | None = None
    previews: list[str] = Field(default_factory=list)
    tsv: str


@dataclass(frozen=True, slots=True)
class CollectedTsv:
    """In-memory TSV payload ready to upload into the Python sandbox."""

    data: bytes
    header: list[str]
    row_count: int
    total_records: int
    truncated: bool
    reason: str | None
    previews: list[str]
    cached: bool = False


def _cell_text(raw: object) -> str:
    if raw is None:
        return ""
    return strip_html_tags(str(raw)).replace("\r", " ").replace("\n", " ").strip()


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


async def collect_table_tsv(
    site_id: str,
    *,
    wdk_step_id: int | None,
    request: TableRequest | None,
    columns: list[str],
    byte_cap: int,
) -> CollectedTsv:
    """Paginate a WDK step or standalone search report into TSV bytes."""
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
    return CollectedTsv(
        data=buf.getvalue().encode("utf-8"),
        header=header,
        row_count=row_count,
        total_records=total_records,
        truncated=truncated,
        reason=reason,
        previews=previews,
    )


def _request_key_payload(
    site_id: str, request: TableRequest, columns: Sequence[str], byte_cap: int
) -> dict[str, object]:
    return {
        "siteId": site_id,
        "recordType": request.record_type,
        "searchName": request.search_name,
        "parameters": dict(sorted(request.parameters.items())),
        "contains": request.contains,
        "columns": list(columns),
        "byteCap": byte_cap,
    }


async def collect_request_tsv_cached(
    site_id: str, request: TableRequest, columns: list[str], byte_cap: int
) -> CollectedTsv:
    """Fetch a standalone request TSV, caching anonymous searches by site build."""
    typed_params = {k: StringValue(value=v) for k, v in request.parameters.items()}
    can_cache = is_wdk_cache_configured() and is_cacheable_search(
        request.search_name, typed_params
    )
    if not can_cache:
        return await collect_table_tsv(
            site_id,
            wdk_step_id=None,
            request=request,
            columns=columns,
            byte_cap=byte_cap,
        )
    key_payload = _request_key_payload(site_id, request, columns, byte_cap)
    cached_raw = await read_cached_bytes(
        site_id=site_id,
        kind="sandbox_tsv",
        key_payload=key_payload,
        schema_version=_TSV_CACHE_SCHEMA,
    )
    if cached_raw is not None:
        envelope = _CachedTsvEnvelope.model_validate_json(cached_raw)
        return CollectedTsv(
            data=envelope.tsv.encode("utf-8"),
            header=envelope.header,
            row_count=envelope.row_count,
            total_records=envelope.total_records,
            truncated=envelope.truncated,
            reason=envelope.reason,
            previews=envelope.previews,
            cached=True,
        )
    collected = await collect_table_tsv(
        site_id, wdk_step_id=None, request=request, columns=columns, byte_cap=byte_cap
    )
    payload = json.dumps(
        {
            "header": collected.header,
            "rowCount": collected.row_count,
            "totalRecords": collected.total_records,
            "truncated": collected.truncated,
            "reason": collected.reason,
            "previews": collected.previews,
            "tsv": collected.data.decode("utf-8"),
        },
        separators=(",", ":"),
    ).encode("utf-8")
    await write_cached_bytes(
        site_id=site_id,
        kind="sandbox_tsv",
        key_payload=key_payload,
        data=payload,
        schema_version=_TSV_CACHE_SCHEMA,
    )
    return collected
