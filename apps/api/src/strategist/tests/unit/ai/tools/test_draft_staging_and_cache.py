"""Tests for draft sandbox staging, cross-turn staged_tables pin, and TSV caching."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from pydantic_ai import ModelRetry, UploadedFile
from veupathdb.domain.strategy import (
    COMBINE_SEARCH_NAME,
    CombineOp,
    StrategyStepNode,
)
from veupathdb_mcp.records import TableRequest
from veupathdb_mcp.wdk import IdListDataset

from strategist.ai.graph.state import StagedTableSpec, StrategyDomainState
from strategist.ai.single.agent import pinned_staged_tables
from strategist.ai.tools.standalone import (
    _draft_staging,
    _sandbox_tsv_collect,
    record_reads,
    sandbox_staging,
)
from strategist.domain.strategy.draft import (
    DraftEntry,
    DraftSampleRecord,
    DraftStepSummary,
)
from strategist.tests._support.run_context import lead_run_context


def _uploaded(filename: str) -> UploadedFile:
    return UploadedFile(
        file_id="file_abc123",
        provider_name="openai",
        identifier=filename,
        media_type="text/tab-separated-values",
    )


def _leaf_entry(
    *,
    handle: str = "d1",
    gene_ids: tuple[str, ...] = ("PF3D7_0100100", "PF3D7_0200200"),
    total_count: int | None = 2,
    read_to_cap: bool = False,
) -> DraftEntry:
    summary = DraftStepSummary(
        handle=handle,
        kind="leaf",
        label="Signal peptide",
        search_name="GenesWithSignalPeptide",
        record_type="transcript",
        parameters={"organism": "Plasmodium falciparum 3D7"},
        total_count=total_count,
        read_to_cap=read_to_cap,
    )
    return DraftEntry(
        summary=summary,
        ast=StrategyStepNode(
            id=handle,
            search_name="GenesWithSignalPeptide",
            parameters={},
        ),
        record_keys=frozenset((gid,) for gid in gene_ids),
        gene_ids=frozenset(gene_ids),
        samples_by_id={
            "PF3D7_0100100": DraftSampleRecord(
                gene_id="PF3D7_0100100",
                gene_name="PfEMP1",
                product="erythrocyte membrane protein 1",
                organism="Plasmodium falciparum 3D7",
            )
        },
    )


def _combined_entry(
    *,
    handle: str = "d3",
    gene_ids: frozenset[str],
    read_to_cap: bool = False,
) -> DraftEntry:
    summary = DraftStepSummary(
        handle=handle,
        kind="combine",
        label="d1 AND d2",
        record_type="transcript",
        operator=CombineOp.INTERSECT,
        total_count=len(gene_ids),
        read_to_cap=read_to_cap,
    )
    return DraftEntry(
        summary=summary,
        ast=StrategyStepNode(
            id=handle,
            search_name=COMBINE_SEARCH_NAME,
            operator=CombineOp.INTERSECT,
            primary_input=StrategyStepNode(id="d1", search_name="A"),
            secondary_input=StrategyStepNode(id="d2", search_name="B"),
        ),
        record_keys=frozenset((gid,) for gid in gene_ids),
        gene_ids=gene_ids,
        samples_by_id={},
    )


async def test_draft_staging_without_columns_skips_wdk_and_records_spec(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ctx = lead_run_context(site_id="plasmodb")
    ctx.deps.state.code_execution_enabled = True
    ctx.deps.drafts.add(_leaf_entry(total_count=10, read_to_cap=True))
    uploaded_bytes: list[bytes] = []

    async def _upload(
        _model_id: str, *, filename: str, data: bytes, media_type: str
    ) -> UploadedFile:
        assert media_type == "text/tab-separated-values"
        uploaded_bytes.append(data)
        return _uploaded(filename)

    collect_spy = AsyncMock(side_effect=AssertionError("WDK must not be called"))
    monkeypatch.setattr(sandbox_staging, "upload_sandbox_file", _upload)
    monkeypatch.setattr(_draft_staging, "collect_table_tsv", collect_spy)

    out = await record_reads.read_records(ctx, draft_handle="d1", to_sandbox=True)
    staged = out.return_value
    assert isinstance(staged, sandbox_staging.StagedTableResult)
    assert staged.row_count == 2
    assert staged.total_records == 10
    assert staged.truncated is True
    assert staged.columns == ["gene_id", "gene_name", "product", "organism"]
    tsv_text = uploaded_bytes[0].decode("utf-8")
    assert "PF3D7_0100100\tPfEMP1\terythrocyte membrane protein 1" in tsv_text
    assert "PF3D7_0200200\t\t\t" in tsv_text
    assert [s.filename for s in ctx.deps.state.domain.staged_tables] == ["draft_d1.tsv"]
    collect_spy.assert_not_awaited()


async def test_draft_staging_leaf_with_columns_calls_collect_tsv(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ctx = lead_run_context(site_id="plasmodb")
    ctx.deps.state.code_execution_enabled = True
    ctx.deps.drafts.add(_leaf_entry())
    seen: list[TableRequest] = []

    async def _collect(
        site_id: str,
        *,
        wdk_step_id: int | None,
        request: TableRequest | None,
        columns: list[str],
        byte_cap: int,
    ) -> _sandbox_tsv_collect.CollectedTsv:
        assert site_id == "plasmodb"
        assert wdk_step_id is None
        assert request is not None
        assert byte_cap > 0
        seen.append(request)
        return _sandbox_tsv_collect.CollectedTsv(
            data=b"record_id\tproduct\nPF3D7_0100100\tPfEMP1\n",
            header=["record_id", "product"],
            row_count=1,
            total_records=1,
            truncated=False,
            reason=None,
            previews=["record_id\tproduct"],
        )

    monkeypatch.setattr(_draft_staging, "collect_table_tsv", _collect)
    monkeypatch.setattr(
        sandbox_staging,
        "upload_sandbox_file",
        AsyncMock(return_value=_uploaded("draft_d1.tsv")),
    )

    staged = await _draft_staging.stage_draft_for_sandbox(
        ctx, draft_handle="d1", columns=["product"]
    )
    assert staged.row_count == 1
    assert seen[0].search_name == "GenesWithSignalPeptide"
    assert seen[0].columns == ["product"]


async def test_combined_draft_above_cap_refuses_and_under_cap_uses_id_list(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ctx = lead_run_context(site_id="plasmodb")
    ctx.deps.state.code_execution_enabled = True
    ctx.deps.drafts.add(
        _combined_entry(
            handle="d_big",
            gene_ids=frozenset(f"PF3D7_{i:07d}" for i in range(50_001)),
        )
    )
    with pytest.raises(ModelRetry, match="commit_strategy"):
        await _draft_staging.stage_draft_for_sandbox(
            ctx, draft_handle="d_big", columns=["product"]
        )

    ctx.deps.drafts.add(
        _combined_entry(handle="d_small", gene_ids=frozenset({"PF3D7_0100100"}))
    )
    monkeypatch.setattr(
        _draft_staging,
        "counted_id_list",
        AsyncMock(
            return_value=IdListDataset(
                search_name="GeneByLocusTag",
                param_name="ds_gene_ids",
                dataset_id=77,
                record_type="transcript",
            )
        ),
    )
    captured: list[TableRequest] = []

    async def _collect(
        _site: str,
        *,
        wdk_step_id: int | None,
        request: TableRequest | None,
        columns: list[str],
        byte_cap: int,
    ) -> _sandbox_tsv_collect.CollectedTsv:
        del wdk_step_id, columns, byte_cap
        assert request is not None
        captured.append(request)
        return _sandbox_tsv_collect.CollectedTsv(
            data=b"record_id\tproduct\nPF3D7_0100100\tPfEMP1\n",
            header=["record_id", "product"],
            row_count=1,
            total_records=1,
            truncated=False,
            reason=None,
            previews=[],
        )

    monkeypatch.setattr(_draft_staging, "collect_table_tsv", _collect)
    monkeypatch.setattr(
        sandbox_staging,
        "upload_sandbox_file",
        AsyncMock(return_value=_uploaded("draft_d_small.tsv")),
    )
    staged = await _draft_staging.stage_draft_for_sandbox(
        ctx, draft_handle="d_small", columns=["product"]
    )
    assert staged.row_count == 1
    assert captured[0].search_name == "GeneByLocusTag"
    assert captured[0].parameters == {"ds_gene_ids": "77"}


async def test_read_records_rejects_invalid_draft_handle_combinations() -> None:
    ctx = lead_run_context(site_id="plasmodb")
    with pytest.raises(ModelRetry, match="requires to_sandbox=True"):
        await record_reads.read_records(ctx, draft_handle="d1")
    with pytest.raises(ModelRetry, match="Do not mix draft_handle"):
        await record_reads.read_records(
            ctx, draft_handle="d1", wdk_step_id=12, to_sandbox=True
        )


async def test_standalone_request_tsv_uses_build_keyed_cache_across_turns(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cache: dict[tuple[str, str], bytes] = {}
    calls = 0

    async def _read(
        *,
        site_id: str,
        kind: str,
        key_payload: dict[str, object],
        schema_version: str = "v1",
    ) -> bytes | None:
        key = (site_id, f"{schema_version}:{kind}:{sorted(key_payload.items())}")
        return cache.get(key)

    async def _write(
        *,
        site_id: str,
        kind: str,
        key_payload: dict[str, object],
        data: bytes,
        schema_version: str = "v1",
    ) -> bool:
        key = (site_id, f"{schema_version}:{kind}:{sorted(key_payload.items())}")
        cache[key] = data
        return True

    async def _collect(
        _site: str,
        *,
        wdk_step_id: int | None,
        request: TableRequest | None,
        columns: list[str],
        byte_cap: int,
    ) -> _sandbox_tsv_collect.CollectedTsv:
        nonlocal calls
        del wdk_step_id, request, columns, byte_cap
        calls += 1
        return _sandbox_tsv_collect.CollectedTsv(
            data=b"record_id\tdisplay_name\nDS_1\tStudy One\n",
            header=["record_id", "display_name"],
            row_count=1,
            total_records=1,
            truncated=False,
            reason=None,
            previews=["record_id\tdisplay_name"],
        )

    monkeypatch.setattr(_sandbox_tsv_collect, "is_wdk_cache_configured", lambda: True)
    monkeypatch.setattr(_sandbox_tsv_collect, "read_cached_bytes", _read)
    monkeypatch.setattr(_sandbox_tsv_collect, "write_cached_bytes", _write)
    monkeypatch.setattr(_sandbox_tsv_collect, "collect_table_tsv", _collect)
    monkeypatch.setattr(
        sandbox_staging,
        "upload_sandbox_file",
        AsyncMock(return_value=_uploaded("plasmodb_dataset_AllDatasets.tsv")),
    )

    req = TableRequest(
        record_type="dataset",
        search_name="AllDatasets",
        columns=["display_name"],
    )
    first_ctx = lead_run_context(site_id="plasmodb")
    first_ctx.deps.state.code_execution_enabled = True
    first = await sandbox_staging.stage_table_for_sandbox(
        first_ctx, site_id="plasmodb", request=req, columns=["display_name"]
    )
    second_ctx = lead_run_context(site_id="plasmodb")
    second_ctx.deps.state.code_execution_enabled = True
    second = await sandbox_staging.stage_table_for_sandbox(
        second_ctx, site_id="plasmodb", request=req, columns=["display_name"]
    )

    assert calls == 1
    assert first.cached is False
    assert second.cached is True
    assert second.row_count == 1
    assert len(cache) == 1


def test_staged_tables_pin_dedup_cap_and_account_clear() -> None:
    domain = StrategyDomainState()
    for idx in range(5):
        domain.record_staged_table(
            StagedTableSpec(
                filename=f"t{idx}.tsv",
                source=f"step:{idx}",
                site_id="plasmodb",
                columns=["record_id", "product"],
                row_count=idx + 1,
                byte_size=100,
                rehydrate_hint=f"rehydrate {idx}",
            )
        )
    assert [s.filename for s in domain.staged_tables] == [
        "t1.tsv",
        "t2.tsv",
        "t3.tsv",
        "t4.tsv",
    ]
    domain.record_staged_table(
        StagedTableSpec(
            filename="t2.tsv",
            source="step:2",
            site_id="plasmodb",
            columns=["record_id", "product"],
            row_count=99,
            byte_size=200,
            rehydrate_hint="rehydrate 2b",
        )
    )
    assert [s.filename for s in domain.staged_tables] == [
        "t1.tsv",
        "t3.tsv",
        "t4.tsv",
        "t2.tsv",
    ]
    assert domain.staged_tables[-1].row_count == 99

    ctx = lead_run_context(site_id="plasmodb")
    ctx.deps.state.code_execution_enabled = False
    assert pinned_staged_tables(ctx) is None
    ctx.deps.state.code_execution_enabled = True
    assert pinned_staged_tables(ctx) is None
    ctx.deps.state.domain = domain
    text = pinned_staged_tables(ctx)
    assert text is not None
    assert "t2.tsv" in text
    assert "99 rows" in text
    assert "rehydrate 2b" in text
    assert "containers reset across turns" in text

    cleared = domain.for_another_account()
    assert cleared.staged_tables == []
    assert SimpleNamespace(domain=cleared).domain.staged_tables == []
