"""Inspect a VEuPathDB Strategist shared conversation link or saved snapshot.

Usage:
    uv run python -m strategist.devtools.read_shared <shared-url-or-token> [--via cedar]
    uv run python -m strategist.devtools.read_shared --snapshot snap.json [--context ctx.json]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import shlex
import shutil
import sys
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx

from strategist.domain.withdrawn_text import ShownText

_DELTA_CHAR_WARN = 4_096
_DELTA_COUNT_WARN = 500
_ARG_CLIP = 140
_RESULT_CLIP = 180
_REPLY_CLIP = 800


@dataclass(frozen=True)
class SharedTarget:
    """Resolved base host and share token."""

    base_url: str | None
    token: str


def parse_shared_target(target: str, *, host: str | None = None) -> SharedTarget:
    """Extract base URL and share token from a share URL or bare token."""
    raw = target.strip().rstrip("/")
    parsed = urlparse(raw)
    if parsed.scheme and parsed.netloc:
        parts = [p for p in parsed.path.split("/") if p]
        if "shared" in parts:
            idx = len(parts) - 1 - parts[::-1].index("shared")
            if idx + 1 < len(parts):
                return SharedTarget(
                    base_url=f"{parsed.scheme}://{parsed.netloc}",
                    token=parts[idx + 1],
                )
        msg = f"Share URL does not contain '/shared/<token>': {target}"
        raise ValueError(msg)
    normalized_host = host.rstrip("/") if host else None
    return SharedTarget(base_url=normalized_host, token=raw)


@dataclass
class _TurnToolCall:
    call_id: str
    step: int
    name: str
    args_summary: str = ""
    status: str = "pending"
    result_summary: str = ""


@dataclass
class _DeltaStats:
    tool_name: str
    count: int = 0
    chars: int = 0


@dataclass
class _TurnTrace:
    index: int
    prompt: str = ""
    llm_steps: int = 0
    step_tokens: list[tuple[int, int, str]] = field(default_factory=list)
    tool_calls: list[_TurnToolCall] = field(default_factory=list)
    delta_stats: dict[str, _DeltaStats] = field(default_factory=dict)
    draft_snapshots: list[tuple[int, bool, str | None]] = field(default_factory=list)
    follow_ups: list[str] = field(default_factory=list)
    reply: ShownText = field(default_factory=ShownText)
    errors: list[str] = field(default_factory=list)
    finish_reason: str | None = None
    stopped: bool = False


def _clip(text: str, limit: int) -> str:
    flat = " ".join(text.split())
    return flat if len(flat) <= limit else flat[: limit - 3] + "..."


def _compact_json(value: object, limit: int) -> str:
    return _clip(json.dumps(value, ensure_ascii=True), limit)


def _summarize_output(name: str, output: object) -> str:
    if isinstance(output, Mapping):
        if "search_name" in output and "required" in output:
            req = len(output.get("required") or ())
            opt = len(output.get("optional") or ())
            return f"overview({output.get('search_name')}, req={req}, opt={opt})"
        if "flags" in output or "total_count" in output or "combined_count" in output:
            keys = [
                k
                for k in (
                    "handle",
                    "total_count",
                    "combined_count",
                    "kept_percent",
                    "added_count",
                    "flags",
                    "wdkStrategyId",
                )
                if k in output and output[k] not in (None, [])
            ]
            return _compact_json({k: output[k] for k in keys}, _RESULT_CLIP)
        if "mismatches" in output and isinstance(output["mismatches"], list):
            return f"mismatches={len(output['mismatches'])}"
    if isinstance(output, list):
        return f"list({len(output)})"
    return _clip(str(output), _RESULT_CLIP) if output is not None else "ok"


def _extract_prompt(chunk: Mapping[str, Any]) -> str:
    msg = chunk.get("message")
    if not isinstance(msg, Mapping):
        return ""
    parts = msg.get("parts")
    if not isinstance(parts, list):
        return ""
    texts = [
        str(part["text"])
        for part in parts
        if isinstance(part, Mapping) and isinstance(part.get("text"), str)
    ]
    return "\n".join(texts)


def _parse_turns(chunks: Sequence[Mapping[str, Any]]) -> list[_TurnTrace]:
    turns: list[_TurnTrace] = []
    current: _TurnTrace | None = None
    by_id: dict[str, _TurnToolCall] = {}
    tool_names: dict[str, str] = {}
    prev_tokens = 0

    for ch in chunks:
        kind = ch.get("type")
        if kind == "user-message":
            current = _TurnTrace(index=len(turns) + 1, prompt=_extract_prompt(ch))
            turns.append(current)
            prev_tokens = 0
            continue
        if current is None:
            current = _TurnTrace(index=1)
            turns.append(current)

        if kind == "start-step":
            current.llm_steps += 1
        elif kind == "tool-input-start":
            cid = str(ch.get("toolCallId") or "")
            tname = str(ch.get("toolName") or "")
            tool_names[cid] = tname
            current.delta_stats.setdefault(cid, _DeltaStats(tool_name=tname))
        elif kind == "tool-input-delta":
            cid = str(ch.get("toolCallId") or "")
            delta = ch.get("inputTextDelta")
            stats = current.delta_stats.setdefault(
                cid, _DeltaStats(tool_name=tool_names.get(cid, ""))
            )
            stats.count += 1
            if isinstance(delta, str):
                stats.chars += len(delta)
        elif kind == "tool-input-available":
            cid = str(ch.get("toolCallId") or "")
            tname = str(ch.get("toolName") or tool_names.get(cid) or "")
            raw_in = ch.get("input")
            filtered = (
                {k: v for k, v in raw_in.items() if k != "reason"}
                if isinstance(raw_in, Mapping)
                else raw_in
            )
            tc = _TurnToolCall(
                call_id=cid,
                step=max(current.llm_steps, 1),
                name=tname,
                args_summary=_compact_json(filtered, _ARG_CLIP),
            )
            current.tool_calls.append(tc)
            by_id[cid] = tc
        elif kind == "tool-output-available":
            cid = str(ch.get("toolCallId") or "")
            entry = by_id.get(cid)
            if entry is not None:
                entry.status = "ok"
                entry.result_summary = _summarize_output(entry.name, ch.get("output"))
        elif kind == "tool-output-error":
            cid = str(ch.get("toolCallId") or "")
            err = str(ch.get("errorText") or "")
            entry = by_id.get(cid)
            if entry is not None:
                entry.status = "error"
                entry.result_summary = _clip(err, _RESULT_CLIP)
            else:
                current.errors.append(
                    f"tool {tool_names.get(cid, cid)} error: {_clip(err, _RESULT_CLIP)}"
                )
        elif kind == "data-lead-usage":
            data = ch.get("data")
            if isinstance(data, Mapping):
                cum = int(data.get("tokens") or 0)
                cost = str(data.get("costUsd") or "0")
                delta_tok = cum - prev_tokens
                prev_tokens = cum
                current.step_tokens.append((current.llm_steps, delta_tok, cost))
        elif kind == "data-draft-snapshot":
            data = ch.get("data")
            if isinstance(data, Mapping):
                steps = data.get("steps")
                step_count = len(steps) if isinstance(steps, list) else 0
                current.draft_snapshots.append(
                    (
                        step_count,
                        bool(data.get("committed", False)),
                        data.get("activeHandle")
                        if isinstance(data.get("activeHandle"), str)
                        else None,
                    )
                )
        elif kind == "data-follow-ups":
            data = ch.get("data")
            if isinstance(data, Mapping) and isinstance(data.get("rows"), list):
                for row in data["rows"]:
                    if isinstance(row, Mapping):
                        r_kind = row.get("kind")
                        r_cnt = row.get("count")
                        cnt_txt = f" ({r_cnt})" if r_cnt is not None else ""
                        current.follow_ups.append(
                            f"{row.get('id')}: [{r_kind}{cnt_txt}] {row.get('label')}"
                        )
        elif kind in {"text-start", "text-delta", "text-end"}:
            part_id = str(ch.get("id") or "")
            delta = ch.get("delta")
            meta = ch.get("providerMetadata")
            current.reply.read(
                kind,
                part_id,
                delta if isinstance(delta, str) else "",
                meta if isinstance(meta, Mapping) else None,
            )
        elif kind == "data-turn-stopped":
            current.stopped = True
        elif kind == "error":
            current.errors.append(_clip(str(ch.get("errorText") or ch), _RESULT_CLIP))
        elif kind == "finish":
            fr = ch.get("finishReason")
            current.finish_reason = str(fr) if fr is not None else "finish"

    return turns


def format_shared_report(
    *,
    head: Mapping[str, Any] | None,
    snapshot: Mapping[str, Any],
    context: Mapping[str, Any] | None,
    full_reply: bool = False,
) -> str:
    """Format a plain-ASCII engineering summary of a shared conversation."""
    lines: list[str] = []
    chunks = snapshot.get("chunks") or []
    turns = _parse_turns(chunks if isinstance(chunks, list) else [])

    if head is not None:
        lines.append(
            f"Shared: {head.get('name', '?')} | site={head.get('siteId', '?')} "
            f"| cursor={head.get('cursor', snapshot.get('cursor', '?'))} "
            f"| turnInFlight={head.get('turnInFlight')} "
            f"| strategyRevision={head.get('strategyRevision', '')!r}"
        )
    else:
        lines.append(
            f"Snapshot: chunks={len(chunks)} cursor={snapshot.get('cursor', '?')}"
        )

    for turn in turns:
        lines.append("")
        status = "stopped" if turn.stopped else (turn.finish_reason or "in-flight")
        cum_tok = sum(delta for _, delta, _ in turn.step_tokens)
        last_cost = turn.step_tokens[-1][2] if turn.step_tokens else "0"
        lines.append(
            f"=== Turn {turn.index} ({status}) | llm_steps={turn.llm_steps} "
            f"| tool_calls={len(turn.tool_calls)} | tokens={cum_tok:,} | cost=${last_cost} ==="
        )
        lines.append(f"User: {_clip(turn.prompt, 240)}")

        anomalies = [
            (cid, st)
            for cid, st in turn.delta_stats.items()
            if st.chars >= _DELTA_CHAR_WARN or st.count >= _DELTA_COUNT_WARN
        ]
        lines.extend(
            f"ANOMALY tool-input-delta: {st.tool_name} ({cid[:12]}) "
            f"count={st.count} chars={st.chars:,}"
            for cid, st in anomalies
        )
        lines.extend(f"ERROR: {err}" for err in turn.errors)

        by_step: dict[int, list[_TurnToolCall]] = defaultdict(list)
        for tc in turn.tool_calls:
            by_step[tc.step].append(tc)
        tok_by_step = {step: delta for step, delta, _ in turn.step_tokens}
        for step_no in sorted(set(by_step) | set(tok_by_step)):
            delta = tok_by_step.get(step_no)
            tok_txt = f" (+{delta:,} tok)" if delta is not None else ""
            lines.append(f"  Step {step_no}{tok_txt}:")
            lines.extend(
                f"    - {tc.name}({tc.args_summary}) -> [{tc.status}] {tc.result_summary}"
                for tc in by_step.get(step_no, [])
            )

        if turn.draft_snapshots:
            last_steps, last_comm, last_active = turn.draft_snapshots[-1]
            lines.append(
                f"  Drafts: {len(turn.draft_snapshots)} snapshots | "
                f"last={last_steps} steps | committed={last_comm} | active={last_active}"
            )
        if turn.follow_ups:
            lines.append("  Follow-ups:")
            lines.extend(f"    * {row}" for row in turn.follow_ups)

        reply = turn.reply.text()
        if reply:
            shown = reply if full_reply else _clip(reply, _REPLY_CLIP)
            lines.append(f"  Reply ({len(reply)} chars): {shown}")

    if context and isinstance(context.get("strategy"), Mapping):
        strat = context["strategy"]
        steps = strat.get("steps") or []
        lines.append("")
        wdk_id = strat.get("wdkStrategyId")
        wdk_txt = f" | wdkStrategyId={wdk_id}" if wdk_id is not None else ""
        lines.append(
            f"=== Committed Strategy | site={strat.get('siteId')}"
            f"{wdk_txt} | steps={len(steps)} "
            f"| revision={strat.get('strategyRevision')!r} ==="
        )
        for step in steps:
            if not isinstance(step, Mapping):
                continue
            label = (
                step.get("displayName") or step.get("searchName") or step.get("kind")
            )
            detail = step.get("searchName") or step.get("operator") or ""
            size = step.get("estimatedSize")
            lines.append(f"  - {step.get('id')}: {label} [{detail}] -> {size}")

    return "\n".join(lines)


async def _run_ssh_curl(ssh_bin: str, via: str, remote_cmd: str) -> str:
    proc = await asyncio.create_subprocess_exec(
        ssh_bin,
        via,
        remote_cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await proc.communicate()
    if proc.returncode != 0:
        err = stderr.decode(errors="replace").strip()
        msg = f"ssh curl via {via} failed ({proc.returncode}): {err}"
        raise RuntimeError(msg)
    return stdout.decode()


def _fetch_via_ssh(via: str, url: str, headers: Mapping[str, str]) -> Any:
    ssh_bin = shutil.which("ssh")
    if ssh_bin is None:
        msg = "ssh executable not found on PATH"
        raise RuntimeError(msg)
    curl_parts = ["curl", "-fsS"]
    for key, value in headers.items():
        curl_parts.extend(["-H", f"{key}: {value}"])
    curl_parts.append(url)
    remote_cmd = shlex.join(curl_parts)
    return json.loads(asyncio.run(_run_ssh_curl(ssh_bin, via, remote_cmd)))


def _fetch_json(
    url: str,
    *,
    headers: Mapping[str, str],
    via: str | None,
    proxy: str | None,
) -> Any:
    if via is not None:
        return _fetch_via_ssh(via, url, headers)
    with httpx.Client(proxy=proxy, timeout=30.0) as client:
        response = client.get(url, headers=headers)
        response.raise_for_status()
        return response.json()


def _parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="strategist.devtools.read_shared",
        description="Read and summarize a shared Strategist conversation.",
    )
    parser.add_argument("target", nargs="?", help="Shared URL or token.")
    parser.add_argument("--host", help="Base host URL when passing a bare token.")
    parser.add_argument("--password", default="", help="Optional share password.")
    parser.add_argument(
        "--via",
        help="SSH host (for example 'cedar') to run curl through.",
    )
    parser.add_argument("--proxy", help="HTTP/HTTPS proxy URL for direct fetches.")
    parser.add_argument(
        "--out", type=Path, help="Save fetched JSON files to directory."
    )
    parser.add_argument("--head", type=Path, help="Read head JSON from a local file.")
    parser.add_argument(
        "--snapshot", type=Path, help="Read snapshot JSON from a local file."
    )
    parser.add_argument(
        "--context", type=Path, help="Read context JSON from a local file."
    )
    parser.add_argument(
        "--full-reply", action="store_true", help="Do not truncate reply prose."
    )
    parser.add_argument(
        "--include-in-flight",
        action="store_true",
        help="Include in-flight chunks from an active turn in the snapshot.",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse_args(argv)
    if args.snapshot is not None:
        head = json.loads(args.head.read_text()) if args.head is not None else None
        snapshot = json.loads(args.snapshot.read_text())
        context = (
            json.loads(args.context.read_text()) if args.context is not None else None
        )
        print(
            format_shared_report(
                head=head,
                snapshot=snapshot,
                context=context,
                full_reply=args.full_reply,
            )
        )
        return 0

    if not args.target:
        print("Provide a shared URL/token or --snapshot <path>.", file=sys.stderr)
        return 2

    target = parse_shared_target(args.target, host=args.host)
    if not target.base_url:
        print("Pass a full shared URL or --host <base-url>.", file=sys.stderr)
        return 2

    api_root = f"{target.base_url}/strategist/api/v1/shared/{target.token}"
    headers = {"X-Share-Password": args.password} if args.password else {}
    head = _fetch_json(api_root, headers=headers, via=args.via, proxy=args.proxy)
    snapshot_query = (
        "?includeInFlight=true"
        if args.include_in_flight or head.get("turnInFlight")
        else ""
    )
    snapshot = _fetch_json(
        f"{api_root}/snapshot{snapshot_query}",
        headers=headers,
        via=args.via,
        proxy=args.proxy,
    )
    context = (
        _fetch_json(
            f"{api_root}/context", headers=headers, via=args.via, proxy=args.proxy
        )
        if head.get("includeContext")
        else None
    )
    if args.out is not None:
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / "head.json").write_text(json.dumps(head, indent=2))
        (args.out / "snapshot.json").write_text(json.dumps(snapshot, indent=2))
        if context is not None:
            (args.out / "context.json").write_text(json.dumps(context, indent=2))

    print(
        format_shared_report(
            head=head,
            snapshot=snapshot,
            context=context,
            full_reply=args.full_reply,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
