"""Unit tests for per-turn token breakdown, tool-surface diagnostics, and usage reports."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from assistant_core.platform.telemetry import TurnTelemetry
from assistant_core.platform.types import PaidBy
from pydantic_ai import Agent, ModelRetry, RunContext
from pydantic_ai.messages import (
    ModelMessage,
    ModelResponse,
    TextPart,
    ToolCallPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.tools import ToolDefinition
from pydantic_ai.usage import RequestUsage

from strategist.ai.capabilities.metering import (
    ModelSpend,
    SpendMeter,
    UsageBuckets,
    usage_buckets_from_run_usage,
)
from strategist.ai.capabilities.telemetry import TurnDiagnostics, build_turn_telemetry
from strategist.devtools import inspector
from strategist.devtools.capture import RunCapture
from strategist.devtools.models import RunSummary
from strategist.devtools.usage import build_report, render
from strategist.persistence.repositories.usage_report import TurnUsageRow


def _buckets_from_usage(usage: RequestUsage) -> UsageBuckets:
    return usage_buckets_from_run_usage(usage)


def test_spend_from_run_usage_splits_inclusive_buckets_and_preserves_legacy_positional_init() -> (
    None
):
    legacy = ModelSpend(100, Decimal("0.01"), PaidBy.DEPLOYMENT)
    assert legacy.tokens == 100
    assert legacy.cost_usd == Decimal("0.01")

    buckets = _buckets_from_usage(
        RequestUsage(
            input_tokens=1_200,
            cache_read_tokens=800,
            cache_write_tokens=100,
            output_tokens=250,
            output_reasoning_tokens=90,
        )
    )
    assert buckets.input_uncached_tokens == 300
    assert buckets.cache_read_tokens == 800
    assert buckets.cache_write_tokens == 100
    assert buckets.output_visible_tokens == 160
    assert buckets.output_reasoning_tokens == 90


async def test_turn_diagnostics_measures_offered_tools_payload_chars_and_retries() -> (
    None
):
    diagnostics = TurnDiagnostics()
    calls = 0

    def _model(_messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        nonlocal calls
        calls += 1
        if calls == 1:
            return ModelResponse(
                parts=[ToolCallPart(tool_name="flaky_tool", args={"attempt": 1})]
            )
        if calls == 2:
            return ModelResponse(
                parts=[ToolCallPart(tool_name="flaky_tool", args={"attempt": 2})]
            )
        return ModelResponse(parts=[TextPart("finished")])

    async def _hide(
        ctx: RunContext[object], td: ToolDefinition
    ) -> ToolDefinition | None:
        del ctx, td
        return None

    agent = Agent(FunctionModel(_model))

    @agent.tool_plain(prepare=_hide)
    def hidden_tool() -> str:
        """Should not be counted in offered tools."""
        return "hidden"

    retry_msg = "try again"

    @agent.tool_plain
    def flaky_tool(attempt: int) -> str:
        """Retry on first call, succeed on second."""
        if attempt == 1:
            raise ModelRetry(retry_msg)
        return "x" * 250

    meter = SpendMeter(
        spent=[
            ModelSpend(tokens=400, cost_usd=Decimal("0.004"), paid_by=PaidBy.DEPLOYMENT)
        ],
        breakdowns=[
            UsageBuckets(
                input_uncached_tokens=120,
                cache_read_tokens=180,
                cache_write_tokens=0,
                output_visible_tokens=60,
                output_reasoning_tokens=40,
                requests=2,
                tool_calls=1,
            )
        ],
    )
    await agent.run("go", capabilities=[diagnostics])

    telemetry = build_turn_telemetry(
        meter=meter,
        diagnostics=diagnostics,
        model_id="openai:gpt-5.4",
        reasoning_effort="medium",
        paid_by=PaidBy.DEPLOYMENT,
    )
    assert telemetry.offered_tools_count == 1
    assert telemetry.offered_tools_chars is not None
    assert telemetry.offered_tools_chars > 20
    assert telemetry.tool_retries == 1
    assert telemetry.top_tool_payload_chars == {"flaky_tool": 250}
    assert telemetry.input_uncached_tokens == 120
    assert telemetry.cache_read_tokens == 180
    assert telemetry.output_visible_tokens == 60
    assert telemetry.output_reasoning_tokens == 40
    assert telemetry.model_id == "openai:gpt-5.4"
    assert telemetry.reasoning_effort == "medium"
    assert telemetry.paid_by is PaidBy.DEPLOYMENT
    assert telemetry.wall_seconds is not None
    assert telemetry.wall_seconds >= 0.0


def test_usage_report_aggregates_mixed_legacy_and_enriched_turns() -> None:
    conv = UUID("12121212-1212-1212-1212-121212121212")
    user = UUID("34343434-3434-3434-3434-343434343434")
    legacy_row = TurnUsageRow(
        conversation_id=conv,
        conversation_name="legacy",
        site_id="plasmodb",
        assistant_id="strategist",
        user_id=user,
        user_external_id="u1",
        created_at=datetime(2026, 10, 1, tzinfo=UTC),
        total_tokens=100,
        cost_usd=Decimal("0.0100"),
    )
    enriched_row = TurnUsageRow(
        conversation_id=conv,
        conversation_name="legacy",
        site_id="plasmodb",
        assistant_id="strategist",
        user_id=user,
        user_external_id="u1",
        created_at=datetime(2026, 10, 1, tzinfo=UTC),
        total_tokens=1500,
        cost_usd=Decimal("0.0200"),
        input_uncached_tokens=200,
        cache_read_tokens=800,
        cache_write_tokens=100,
        output_visible_tokens=300,
        output_reasoning_tokens=100,
        offered_tools_count=26,
        offered_tools_chars=18000,
        tool_retries=1,
        model_id="openai:gpt-5.4",
        reasoning_effort="medium",
        paid_by=PaidBy.DEPLOYMENT,
        wall_seconds=3.5,
        top_tool_payload_chars={"probe_search": 2400},
    )

    report = build_report([legacy_row, enriched_row])
    rendered = render(report)

    assert report.cache_read_tokens == 800
    assert report.input_uncached_tokens == 200
    assert pytest.approx(report.cache_hit_pct, rel=1e-3) == 80.0
    assert report.tool_retries == 1
    assert any(line.label == "openai:gpt-5.4 (medium)" for line in report.models)
    assert any(line.label == "plasmodb" for line in report.sites)
    assert any(line.label == "deployment" for line in report.payers)
    assert report.top_tools == [("probe_search", 2400)]
    assert "cache hit %" in rendered
    assert "openai:gpt-5.4 (medium)" in rendered
    assert "probe_search" in rendered


def test_run_capture_persists_telemetry_into_summary_and_inspector_renders_it(
    tmp_path: Path,
) -> None:
    capture = RunCapture(
        conversation_id=uuid4(),
        turn_id=uuid4(),
        run_dir=tmp_path,
        quiet=True,
    )
    capture.attach_telemetry(
        TurnTelemetry(
            input_uncached_tokens=150,
            cache_read_tokens=850,
            cache_write_tokens=0,
            output_visible_tokens=80,
            output_reasoning_tokens=20,
            offered_tools_count=25,
            offered_tools_chars=17500,
            tool_retries=0,
            model_id="openai:gpt-5.4",
            reasoning_effort="low",
            paid_by=PaidBy.DEPLOYMENT,
            wall_seconds=1.25,
            top_tool_payload_chars={"read_records": 1800},
        )
    )
    capture.flush()

    loaded = RunSummary.model_validate_json((tmp_path / "summary.json").read_text())
    assert loaded.telemetry is not None
    assert loaded.telemetry.offered_tools_count == 25
    text = inspector.render_telemetry(tmp_path)
    assert "openai:gpt-5.4" in text
    assert "85.0% hit" in text
    assert "read_records" in text
