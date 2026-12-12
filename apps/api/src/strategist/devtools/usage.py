"""Cost and tokens per conversation, per researcher and per day, from the database.

Usage::

    python -m strategist.devtools.usage report [--since 2026-10-01] [--site plasmodb]
"""

from __future__ import annotations

import argparse
import asyncio
from collections import defaultdict
from collections.abc import Callable, Iterable, Sequence
from datetime import date
from decimal import Decimal
from uuid import UUID

from assistant_core.platform.db import async_session_factory
from pydantic import BaseModel, ConfigDict

from strategist.persistence.repositories.usage_report import (
    TurnUsageRow,
    UsageReportRepository,
)


class UsageLine(BaseModel):
    """One group's turns, tokens and cost."""

    model_config = ConfigDict(frozen=True)

    label: str
    turns: int
    total_tokens: int
    cost_usd: Decimal


class ConversationLine(UsageLine):
    """One conversation's totals, with where and by whom it ran."""

    site_id: str
    assistant_id: str
    user: str


class UsageReport(BaseModel):
    """Every grouping the report prints, and the averages over conversations."""

    model_config = ConfigDict(frozen=True)

    conversations: list[ConversationLine]
    users: list[UsageLine]
    days: list[UsageLine]
    models: list[UsageLine]
    sites: list[UsageLine]
    payers: list[UsageLine]
    turns_per_conversation: Decimal
    cost_per_conversation: Decimal
    cost_per_turn: Decimal
    input_uncached_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    output_visible_tokens: int = 0
    output_reasoning_tokens: int = 0
    embedding_tokens: int = 0
    cache_hit_pct: float = 0.0
    avg_offered_tools_count: float = 0.0
    avg_offered_tools_chars: float = 0.0
    tool_retries: int = 0
    top_tools: list[tuple[str, int]] = []


def _user(row: TurnUsageRow) -> str:
    return row.user_external_id or str(row.user_id)


def _model_label(row: TurnUsageRow) -> str:
    model = row.model_id or "unknown"
    return f"{model} ({row.reasoning_effort})" if row.reasoning_effort else model


def _payer_label(row: TurnUsageRow) -> str:
    return row.paid_by.value if row.paid_by is not None else "unknown"


def _grouped[KeyT](
    rows: Iterable[TurnUsageRow], key: Callable[[TurnUsageRow], KeyT]
) -> dict[KeyT, list[TurnUsageRow]]:
    groups: dict[KeyT, list[TurnUsageRow]] = defaultdict(list)
    for row in rows:
        groups[key(row)].append(row)
    return dict(groups)


def _line(label: str, rows: Sequence[TurnUsageRow]) -> UsageLine:
    return UsageLine(
        label=label,
        turns=len(rows),
        total_tokens=sum(row.total_tokens for row in rows),
        cost_usd=sum((row.cost_usd for row in rows), Decimal(0)),
    )


def _ratio(numerator: Decimal, denominator: int) -> Decimal:
    return numerator / denominator if denominator else Decimal(0)


def _sorted_lines(
    rows: Sequence[TurnUsageRow], key: Callable[[TurnUsageRow], str]
) -> list[UsageLine]:
    lines = [_line(label, group) for label, group in _grouped(rows, key).items()]
    return sorted(lines, key=lambda line: (-line.cost_usd, line.label))


def _top_tools(rows: Sequence[TurnUsageRow]) -> list[tuple[str, int]]:
    totals: dict[str, int] = defaultdict(int)
    for row in rows:
        for tool, chars in (row.top_tool_payload_chars or {}).items():
            totals[tool] += chars
    return sorted(totals.items(), key=lambda pair: (-pair[1], pair[0]))[:10]


def build_report(rows: Sequence[TurnUsageRow]) -> UsageReport:
    """Group the turns by conversation, by researcher and by UTC day."""
    by_conversation: dict[UUID, list[TurnUsageRow]] = _grouped(
        rows, lambda row: row.conversation_id
    )
    conversations = [
        ConversationLine(
            **_line(turns[0].conversation_name or str(cid), turns).model_dump(),
            site_id=turns[0].site_id,
            assistant_id=turns[0].assistant_id,
            user=_user(turns[0]),
        )
        for cid, turns in by_conversation.items()
    ]
    total_cost = sum((row.cost_usd for row in rows), Decimal(0))
    uncached = sum(row.input_uncached_tokens or 0 for row in rows)
    cache_read = sum(row.cache_read_tokens or 0 for row in rows)
    cache_write = sum(row.cache_write_tokens or 0 for row in rows)
    visible = sum(row.output_visible_tokens or 0 for row in rows)
    reasoning = sum(row.output_reasoning_tokens or 0 for row in rows)
    embedding = sum(row.embedding_tokens or 0 for row in rows)
    total_input = uncached + cache_read
    cache_hit_pct = (cache_read / total_input * 100.0) if total_input > 0 else 0.0
    offered_counts = [
        row.offered_tools_count for row in rows if row.offered_tools_count is not None
    ]
    offered_chars = [
        row.offered_tools_chars for row in rows if row.offered_tools_chars is not None
    ]
    avg_count = sum(offered_counts) / len(offered_counts) if offered_counts else 0.0
    avg_chars = sum(offered_chars) / len(offered_chars) if offered_chars else 0.0
    return UsageReport(
        conversations=sorted(conversations, key=lambda line: -line.cost_usd),
        users=[_line(user, turns) for user, turns in _grouped(rows, _user).items()],
        days=[
            _line(day.isoformat(), turns)
            for day, turns in sorted(
                _grouped(rows, lambda row: row.created_at.date()).items()
            )
        ],
        models=_sorted_lines(rows, _model_label),
        sites=_sorted_lines(rows, lambda row: row.site_id),
        payers=_sorted_lines(rows, _payer_label),
        turns_per_conversation=_ratio(Decimal(len(rows)), len(conversations)),
        cost_per_conversation=_ratio(total_cost, len(conversations)),
        cost_per_turn=_ratio(total_cost, len(rows)),
        input_uncached_tokens=uncached,
        cache_read_tokens=cache_read,
        cache_write_tokens=cache_write,
        output_visible_tokens=visible,
        output_reasoning_tokens=reasoning,
        embedding_tokens=embedding,
        cache_hit_pct=round(cache_hit_pct, 2),
        avg_offered_tools_count=round(avg_count, 1),
        avg_offered_tools_chars=round(avg_chars, 1),
        tool_retries=sum(row.tool_retries or 0 for row in rows),
        top_tools=_top_tools(rows),
    )


def _conversation_name(line: ConversationLine) -> str:
    return f"{line.label}  [{line.site_id} {line.assistant_id} {line.user}]"


def _table[LineT: UsageLine](
    title: str,
    lines: Sequence[LineT],
    name: Callable[[LineT], str] = lambda line: line.label,
) -> list[str]:
    out = [f"\n{title}", f"{'turns':>6} {'tokens':>12} {'cost_usd':>10}  name"]
    out.extend(
        f"{line.turns:>6} {line.total_tokens:>12} {line.cost_usd:>10.4f}  {name(line)}"
        for line in lines
    )
    return out


def render(report: UsageReport) -> str:
    """The report as plain text tables."""
    lines = [
        *_table("Per conversation", report.conversations, _conversation_name),
        *_table("Per researcher", report.users),
        *_table("Per model", report.models),
        *_table("Per site", report.sites),
        *_table("Per payer", report.payers),
        *_table("Per day (UTC)", report.days),
        "\nAverages",
        f"  turns per conversation {report.turns_per_conversation:.2f}",
        f"  cost per conversation  {report.cost_per_conversation:.4f} USD",
        f"  cost per turn          {report.cost_per_turn:.4f} USD",
        "\nBreakdown totals",
        f"  input uncached         {report.input_uncached_tokens}",
        f"  cache read             {report.cache_read_tokens} (cache hit % {report.cache_hit_pct:.1f}%)",
        f"  cache write            {report.cache_write_tokens}",
        f"  output visible         {report.output_visible_tokens}",
        f"  output reasoning       {report.output_reasoning_tokens}",
        f"  embedding              {report.embedding_tokens}",
        f"  avg offered tools      {report.avg_offered_tools_count:.1f} ({report.avg_offered_tools_chars:.0f} chars)",
        f"  tool retries           {report.tool_retries}",
    ]
    if report.top_tools:
        lines.append("\nTop tools by payload chars")
        lines.extend(f"  {chars:>10}  {tool}" for tool, chars in report.top_tools)
    return "\n".join(lines)


async def _report(since: date | None, site_id: str | None) -> str:
    async with async_session_factory() as session:
        rows = await UsageReportRepository(session).turns(since=since, site_id=site_id)
    return render(build_report(rows))


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m strategist.devtools.usage")
    commands = parser.add_subparsers(dest="command", required=True)
    report = commands.add_parser("report", help="Print cost and tokens by group.")
    report.add_argument("--since", type=date.fromisoformat, default=None)
    report.add_argument("--site", default=None)
    args = parser.parse_args(argv)
    print(asyncio.run(_report(args.since, args.site)))


if __name__ == "__main__":
    main()
