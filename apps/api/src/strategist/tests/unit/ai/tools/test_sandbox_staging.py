"""Unit tests for mid-turn sandbox staging limits, caching, and output truncation."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest
from pydantic_ai import ModelRetry, UploadedFile
from veupathdb.wdk import WDKAnswer

from strategist.ai.single.code_execution import (
    MAX_STAGED_COLUMNS,
    MAX_STAGED_FILES_PER_TURN,
    MAX_STAGED_TURN_BYTES,
    truncate_head_tail,
)
from strategist.ai.tools.standalone import _sandbox_tsv_collect, sandbox_staging
from strategist.ai.tools.standalone.sandbox_staging import stage_table_for_sandbox
from strategist.tests._support.run_context import lead_run_context


def _answer(rows: list[tuple[str, dict[str, str]]], total: int) -> WDKAnswer:
    return WDKAnswer.model_validate(
        {
            "meta": {"totalCount": total, "responseCount": len(rows)},
            "records": [
                {
                    "displayName": gid,
                    "id": [{"name": "source_id", "value": gid}],
                    "attributes": attrs,
                }
                for gid, attrs in rows
            ],
        }
    )


def test_truncate_head_tail_preserves_head_and_tail() -> None:
    short = "hello world"
    assert truncate_head_tail(short, limit=100) == short

    long_text = ("A" * 8000) + ("Z" * 8000)
    cut = truncate_head_tail(long_text, limit=1000)
    assert cut.startswith("A" * 600)
    assert cut.endswith("Z" * 400)
    assert "truncated" in cut


async def test_staging_refuses_gemini_wildcard_and_limits(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(sandbox_staging, "is_mock_deployment", lambda: False)
    ctx = lead_run_context()
    ctx.deps.sandbox_model_id = "google:gemini-2.5-flash"
    with pytest.raises(ModelRetry, match="Gemini"):
        await stage_table_for_sandbox(ctx, site_id="plasmodb", wdk_step_id=10)

    ctx.deps.sandbox_model_id = "openai:gpt-5.4-mini"
    with pytest.raises(ModelRetry, match="wildcard"):
        await stage_table_for_sandbox(
            ctx, site_id="plasmodb", wdk_step_id=10, columns=["*"]
        )

    with pytest.raises(ModelRetry, match=str(MAX_STAGED_COLUMNS)):
        await stage_table_for_sandbox(
            ctx,
            site_id="plasmodb",
            wdk_step_id=10,
            columns=[f"c{i}" for i in range(MAX_STAGED_COLUMNS + 1)],
        )

    ctx.deps.sandbox_files_staged = MAX_STAGED_FILES_PER_TURN
    with pytest.raises(ModelRetry, match="per-turn limit"):
        await stage_table_for_sandbox(ctx, site_id="plasmodb", wdk_step_id=10)

    ctx.deps.sandbox_files_staged = 0
    ctx.deps.sandbox_bytes_staged = MAX_STAGED_TURN_BYTES
    with pytest.raises(ModelRetry, match="staging budget"):
        await stage_table_for_sandbox(ctx, site_id="plasmodb", wdk_step_id=10)


async def test_staging_uploads_tsv_caches_and_reports_truncation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(sandbox_staging, "is_mock_deployment", lambda: False)
    rows = [(f"G{i}", {"product": f"kinase {'x' * 40}"}) for i in range(5)]
    monkeypatch.setattr(
        _sandbox_tsv_collect,
        "_fetch_page",
        AsyncMock(return_value=_answer(rows, total=5)),
    )
    uploaded: list[bytes] = []

    async def _upload(
        model_id: str, *, filename: str, data: bytes, media_type: str
    ) -> UploadedFile:
        del model_id, media_type
        uploaded.append(data)
        return UploadedFile(
            file_id="file-1",
            provider_name="openai",
            media_type="text/tab-separated-values",
            identifier=filename,
        )

    monkeypatch.setattr(sandbox_staging, "upload_sandbox_file", _upload)
    ctx = lead_run_context()
    ctx.deps.sandbox_model_id = "openai:gpt-5.4-mini"

    first = await stage_table_for_sandbox(
        ctx, site_id="plasmodb", wdk_step_id=77, columns=["product"]
    )
    assert first.filename == "step_77.tsv"
    assert first.row_count == 5
    assert first.truncated is False
    assert first.container_path == "/mnt/data/file-1-step_77.tsv"
    assert ctx.deps.sandbox_files_staged == 1
    assert len(ctx.deps.sandbox_files) == 1
    assert len(uploaded) == 1

    cached = await stage_table_for_sandbox(
        ctx, site_id="plasmodb", wdk_step_id=77, columns=["product"]
    )
    assert cached.cached is True
    assert len(uploaded) == 1

    monkeypatch.setattr(sandbox_staging, "MAX_STAGED_FILE_BYTES", 100)
    ctx.deps.sandbox_staged_cache.clear()
    trunc = await stage_table_for_sandbox(
        ctx, site_id="plasmodb", wdk_step_id=88, columns=["product"]
    )
    assert trunc.truncated is True
    assert trunc.row_count < 5
    assert "TRUNCATED" in trunc.note


async def test_staging_refuses_id_only_result_when_columns_omitted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(sandbox_staging, "is_mock_deployment", lambda: False)
    monkeypatch.setattr(
        _sandbox_tsv_collect,
        "_fetch_page",
        AsyncMock(return_value=_answer([("DS_1", {}), ("DS_2", {})], total=2)),
    )
    upload = AsyncMock()
    monkeypatch.setattr(sandbox_staging, "upload_sandbox_file", upload)
    ctx = lead_run_context()
    ctx.deps.sandbox_model_id = "openai:gpt-5.4-mini"

    with pytest.raises(ModelRetry, match="list_columns"):
        await stage_table_for_sandbox(ctx, site_id="hostdb", wdk_step_id=10, columns=[])

    upload.assert_not_awaited()
    assert ctx.deps.sandbox_files_staged == 0
