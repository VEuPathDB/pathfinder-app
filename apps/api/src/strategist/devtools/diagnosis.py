from __future__ import annotations

import json
import re
from collections import defaultdict
from typing import get_args

from assistant_core.capabilities.repetition_guard import BlockRule, RepetitionBlock

from strategist.devtools.models import (
    Anomaly,
    CapturedToolCall,
    RunSummary,
    SearchArgs,
)

LOOP_THRESHOLD = 5
BUDGET_WARN_TOKENS = 200_000
SERVICE_ERROR_THRESHOLD = 2

_SERVICE_ERROR_RE = re.compile(
    r"5\d\d (?:internal server error|server error)|server error '5|"
    r"temporarily unavailable",
    re.IGNORECASE,
)
_COUNT = re.compile(r"(?<!\d)\d{1,9}(?!\d)")


def _evidence(calls: list[CapturedToolCall]) -> list[str]:
    return [f"tools/{c.seq:02d}-{c.tool}.json" for c in calls]


def _catch_22(calls: list[CapturedToolCall]) -> list[Anomaly]:
    missing: dict[tuple[str | None, str | None], list[CapturedToolCall]] = defaultdict(
        list
    )
    unknown: dict[tuple[str | None, str | None], list[CapturedToolCall]] = defaultdict(
        list
    )
    for call in calls:
        for err in call.errors:
            key = (err.search_name, err.param)
            if err.kind == "missing_required":
                missing[key].append(call)
            elif err.kind == "unknown_param":
                unknown[key].append(call)
    out: list[Anomaly] = []
    for key in sorted(
        set(missing) & set(unknown), key=lambda k: (k[0] or "", k[1] or "")
    ):
        search, param = key
        evidence_calls = missing[key] + unknown[key]
        where = f" on {search!r}" if search else ""
        out.append(
            Anomaly(
                kind="validation_catch_22",
                severity="critical",
                message=(
                    f"Parameter {param!r}{where} is required by one validator but "
                    f"rejected as unknown by another - unsatisfiable. The planner "
                    f"cannot produce any value that passes both."
                ),
                evidence=_evidence(evidence_calls),
                details={"param": param, "search_name": search},
            )
        )
    return out


def _guard_refused(call: CapturedToolCall) -> bool:
    """Did the repetition guard produce this call's result?"""
    result = call.result or ""
    return any(
        result.startswith(
            RepetitionBlock(
                tool_name=call.tool, count=int(count), escalated=escalated, rule=rule
            ).message
        )
        for count in _COUNT.findall(result.partition(".")[0])
        for escalated in (False, True)
        for rule in get_args(BlockRule.__value__)
    )


def refused(call: CapturedToolCall) -> bool:
    """The call came back as a retry prompt, or as the repetition guard's text."""
    return call.status == "failed" or _guard_refused(call)


def _failure_streak(calls: list[CapturedToolCall]) -> list[CapturedToolCall]:
    """The longest run of failures no completed call interrupts."""
    longest: list[CapturedToolCall] = []
    streak: list[CapturedToolCall] = []
    for call in calls:
        if call.status == "failed":
            streak = [*streak, call]
            longest = max(longest, streak, key=len)
        elif call.status == "completed":
            streak = []
    return longest


def _identical_completions(calls: list[CapturedToolCall]) -> list[CapturedToolCall]:
    """The completed calls whose arguments an earlier completed call already sent."""
    seen: set[str] = set()
    repeats: list[CapturedToolCall] = []
    for call in calls:
        if call.status != "completed" or _guard_refused(call):
            continue
        key = json.dumps(call.asked, sort_keys=True, default=str)
        if key in seen:
            repeats.append(call)
        seen.add(key)
    return repeats


def _tool_loop(tool: str, calls: list[CapturedToolCall]) -> Anomaly | None:
    failed = _failure_streak(calls)
    repeats = _identical_completions(calls)
    guarded = [c for c in calls if _guard_refused(c)]
    parts: list[str] = []
    if len(failed) >= LOOP_THRESHOLD:
        signatures = {(e.kind, e.param) for c in failed for e in c.errors}
        parts.append(
            f"{tool} failed {len(failed)} times in a row "
            f"({len(signatures) or 'unclassified'} distinct error signatures) "
            f"- the agent is stuck retrying."
        )
    if len(repeats) >= LOOP_THRESHOLD:
        parts.append(
            f"{tool} completed {len(repeats)} calls whose arguments an earlier "
            f"call already sent - the agent re-reads what it holds."
        )
    if guarded:
        parts.append(
            f"The repetition guard refused {len(guarded)} identical call(s) of {tool}."
        )
    if not parts:
        return None
    seen = {c.seq: c for c in failed + repeats + guarded}
    return Anomaly(
        kind="loop",
        severity="critical",
        message=" ".join(parts),
        evidence=_evidence([seen[key] for key in sorted(seen)]),
        details={
            "tool": tool,
            "failures": len(failed),
            "identical_completions": len(repeats),
            "guard_refusals": len(guarded),
        },
    )


def loops(calls: list[CapturedToolCall]) -> list[Anomaly]:
    """One loop per tool that failed in a row, repeated a completed read, or
    met the repetition guard, at ``LOOP_THRESHOLD`` calls or one guard refusal."""
    by_tool: dict[str, list[CapturedToolCall]] = defaultdict(list)
    for call in calls:
        by_tool[call.tool].append(call)
    return [
        anomaly
        for tool in sorted(by_tool)
        if (anomaly := _tool_loop(tool, by_tool[tool])) is not None
    ]


def _wdk_service_errors(calls: list[CapturedToolCall]) -> list[Anomaly]:
    by_search: dict[tuple[str, str | None], list[CapturedToolCall]] = defaultdict(list)
    for call in calls:
        if call.status != "failed" or not call.result:
            continue
        if "SEARCH_UNAVAILABLE" in call.result:
            continue
        if not _SERVICE_ERROR_RE.search(call.result):
            continue
        search = SearchArgs.model_validate(call.args or {}).search_name
        by_search[(call.tool, search)].append(call)
    out: list[Anomaly] = []
    for (tool, search), hits in sorted(
        by_search.items(), key=lambda kv: (kv[0][0], kv[0][1] or "")
    ):
        if len(hits) < SERVICE_ERROR_THRESHOLD:
            continue
        where = f" on {search!r}" if search else ""
        out.append(
            Anomaly(
                kind="wdk_service_error",
                severity="warning",
                message=(
                    f"{tool} hit a WDK server error (5xx){where} {len(hits)} times "
                    f"- the agent retried an unavailable search instead of routing "
                    f"around it. Likely an upstream outage, not a Strategist bug."
                ),
                evidence=_evidence(hits),
                details={"tool": tool, "search_name": search, "count": len(hits)},
            )
        )
    return out


def _budget(summary: RunSummary) -> list[Anomaly]:
    if summary.tokens < BUDGET_WARN_TOKENS:
        return []
    severity = "critical" if summary.status == "error" else "warning"
    return [
        Anomaly(
            kind="budget_burn",
            severity=severity,
            message=(
                f"Turn consumed {summary.tokens} tokens (${summary.cost_usd:.2f}) "
                f"with status={summary.status} - abnormally high."
            ),
            evidence=["summary.json"],
            details={"tokens": summary.tokens, "cost_usd": summary.cost_usd},
        )
    ]


def diagnose(calls: list[CapturedToolCall], summary: RunSummary) -> list[Anomaly]:
    """Run every fingerprint detector over a captured run and return the
    anomalies found, most severe first. Pure; never raises."""

    anomalies = (
        _catch_22(calls) + loops(calls) + _wdk_service_errors(calls) + _budget(summary)
    )
    rank = {"critical": 0, "warning": 1, "info": 2}
    return sorted(anomalies, key=lambda a: rank.get(a.severity, 3))
