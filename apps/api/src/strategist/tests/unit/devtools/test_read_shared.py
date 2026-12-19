"""Unit tests for the strategist.devtools.read_shared CLI and report formatter."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from strategist.devtools.read_shared import (
    format_shared_report,
    main,
    parse_shared_target,
)


def test_parse_shared_target_extracts_host_and_token() -> None:
    url = "https://qa.plasmodb.org/plasmo.qa/app/strategist/shared/tok-123"
    parsed = parse_shared_target(url)
    assert parsed.base_url == "https://qa.plasmodb.org"
    assert parsed.token == "tok-123"

    bare = parse_shared_target("tok-456", host="https://qa.toxodb.org/")
    assert bare.base_url == "https://qa.toxodb.org"
    assert bare.token == "tok-456"

    with pytest.raises(ValueError, match="shared"):
        parse_shared_target("https://qa.plasmodb.org/plasmo.qa/app/strategist/other")


def test_format_shared_report_summarizes_turns_anomalies_and_strategy(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    snap_path = tmp_path / "snapshot.json"
    ctx_path = tmp_path / "context.json"
    snapshot = {
        "cursor": 200,
        "chunks": [
            {
                "type": "user-message",
                "message": {"id": "u1", "parts": [{"type": "text", "text": "Hello"}]},
            },
            {"type": "start-step"},
            {
                "type": "tool-input-start",
                "toolCallId": "c1",
                "toolName": "get_record_types",
            },
            *[
                {
                    "type": "tool-input-delta",
                    "toolCallId": "c1",
                    "inputTextDelta": "x" * 100,
                }
                for _ in range(50)
            ],
            {"type": "tool-output-error", "toolCallId": "c1", "errorText": "Stopped."},
            {"type": "data-turn-stopped", "data": {}},
            {"type": "finish", "finishReason": "other"},
            {
                "type": "user-message",
                "message": {"id": "u2", "parts": [{"type": "text", "text": "Retry"}]},
            },
            {"type": "start-step"},
            {
                "type": "tool-input-available",
                "toolCallId": "c2",
                "toolName": "probe_search",
                "input": {"reason": "check", "search": {"label": "Signal peptide"}},
            },
            {
                "type": "tool-output-available",
                "toolCallId": "c2",
                "output": {"handle": "d1", "total_count": 479, "flags": []},
            },
            {
                "type": "data-draft-snapshot",
                "data": {
                    "steps": [{"handle": "d1"}],
                    "committed": False,
                    "activeHandle": "d1",
                },
            },
            {"type": "data-lead-usage", "data": {"tokens": 1200, "costUsd": "0.002"}},
            {"type": "text-delta", "delta": "Found 479 genes."},
            {"type": "finish", "finishReason": "stop"},
        ],
    }
    context = {
        "strategy": {
            "siteId": "plasmodb",
            "wdkStrategyId": 999,
            "strategyRevision": "rev1",
            "steps": [
                {
                    "id": "s1",
                    "kind": "search",
                    "displayName": "Signal peptide",
                    "searchName": "GenesWithSignalPeptide",
                    "estimatedSize": 479,
                }
            ],
        }
    }
    snap_path.write_text(json.dumps(snapshot))
    ctx_path.write_text(json.dumps(context))

    rc = main(["--snapshot", str(snap_path), "--context", str(ctx_path)])
    assert rc == 0
    out = capsys.readouterr().out
    assert "Turn 1 (stopped)" in out
    assert "ANOMALY tool-input-delta: get_record_types" in out
    assert "Turn 2 (stop)" in out
    assert "probe_search" in out
    assert "Drafts: 1 snapshots | last=1 steps | committed=False | active=d1" in out
    assert "Found 479 genes." in out
    assert "Committed Strategy | site=plasmodb | wdkStrategyId=999" in out

    report = format_shared_report(head=None, snapshot=snapshot, context=context)
    assert "Signal peptide [GenesWithSignalPeptide] -> 479" in report

    redacted = {
        "strategy": {**context["strategy"], "wdkStrategyId": None},
    }
    redacted_report = format_shared_report(
        head=None, snapshot=snapshot, context=redacted
    )
    assert "=== Committed Strategy | site=plasmodb | steps=1" in redacted_report
    assert "wdkStrategyId=" not in redacted_report


def test_format_shared_report_separates_distinct_text_blocks_and_drops_withdrawn() -> (
    None
):
    snapshot = {
        "cursor": 20,
        "chunks": [
            {
                "type": "user-message",
                "message": {"id": "u1", "parts": [{"type": "text", "text": "Hi"}]},
            },
            {"type": "text-start", "id": "draft"},
            {"type": "text-delta", "id": "draft", "delta": "Scratch."},
            {
                "type": "text-end",
                "id": "draft",
                "providerMetadata": {"strategist": {"withdrawn": True}},
            },
            {"type": "text-start", "id": "r1"},
            {"type": "text-delta", "id": "r1", "delta": "Per-sample sums."},
            {"type": "text-end", "id": "r1"},
            {"type": "text-start", "id": "r2"},
            {"type": "text-delta", "id": "r2", "delta": "Thanks for the link."},
            {"type": "text-end", "id": "r2"},
            {"type": "finish", "finishReason": "stop"},
        ],
    }
    report = format_shared_report(head=None, snapshot=snapshot, context=None)
    assert "Scratch." not in report
    assert "Per-sample sums. Thanks for the link." in report
    full = format_shared_report(
        head=None, snapshot=snapshot, context=None, full_reply=True
    )
    assert "Per-sample sums.\n\nThanks for the link." in full


def test_main_requests_include_in_flight_for_live_turn_or_flag(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen_urls: list[str] = []

    def fake_fetch(
        url: str,
        *,
        headers: object,
        via: str | None,
        proxy: str | None,
    ) -> dict[str, object]:
        del headers, via, proxy
        seen_urls.append(url)
        if url.endswith(("/snapshot?includeInFlight=true", "/snapshot")):
            return {"cursor": 10, "chunks": []}
        return {"turnInFlight": True, "includeContext": False}

    monkeypatch.setattr("strategist.devtools.read_shared._fetch_json", fake_fetch)

    rc = main(["https://qa.plasmodb.org/plasmo.qa/app/strategist/shared/tok-live"])
    assert rc == 0
    assert seen_urls == [
        "https://qa.plasmodb.org/strategist/api/v1/shared/tok-live",
        "https://qa.plasmodb.org/strategist/api/v1/shared/tok-live/snapshot?includeInFlight=true",
    ]
