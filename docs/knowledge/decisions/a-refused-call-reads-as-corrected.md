---
type: Decision
title: A refused call reads as corrected, not as a failure
description: A tool call handed back to the model to send again, by a model retry or by a guardrail that raises CallRefused, carries a corrected tool summary and draws a grey retried row; a call the site or the code failed keeps the red error row. Matching the error text in the browser, turning refusals into ordinary outputs and treating every error as corrected were rejected.
tags: [thread, trace, tools, protocol, guardrails]
generated: { by: claude-code/opus-5.5, at: 2026-10-17T00:00:00Z }
status: stable
---

# What was decided

A call the model sent wrong and is told to send again is not a failure, and the trace says
so. Protocol 2.2.0 lets a failed call's `data-tool-summary` carry `status: "corrected"`
(`assistant_core/PROTOCOL.md`, section 6.3), and two producers write it:

- **Every model retry.** The runtime's event stream writes the summary after each
  tool result whose `outcome` is `retried`, with the tool's name as its action and the reason
  as its result. The work line of a corrected call reads the tool's base form, not that name.
- **Every guardrail that refuses a call without spending a retry.** It raises
  `CallRefused` (`assistant_core.capabilities.refused_calls`), a `ToolFailed`, and
  `MarkRefusedCalls`, which `agent_capabilities` gives every agent, carries the summary on
  the failed result. The read-once and refused-call toolsets, the edit and delete rules, the check's record budget and a repeated control test
  raise it. `KeyedRefusalToolset` (`platform/refusals.py`) raises it for every refusal a
  tool body raises (`ProblemsRefusal`, a plain `ModelRetry`, a correctable `AppError`)
  on every toolset that holds refused calls, after it charges the refusal's keys, so a
  refusal never spends the tool's retries. `ChargedArgumentRefusals` does the same for an
  argument the tool's schema or argument validator refuses, and marks that result corrected in
  the run's event stream, because a call refused before it runs passes no execute hook. Once a key is spent it raises `CallSpent`, a plain
  `ToolFailed` carrying "No more attempts for ...", which no summary marks corrected: the call is
  final and draws the red X with that line, never a success.

A read the site broke off, timed out or refused (`ai/capabilities/site_reads.py`) stays a
plain `ToolFailed` and draws the red X, and so does a turn that failed. The client reads a
corrected call as row status `corrected` (`@veupathdb/assistant-client`); `TraceRow` draws a
grey retry glyph with the reason as the row's line. The scripted model reads a refusal by
either error outcome (`assistant_core.models.scripted.refused_returns`), so it answers both producers.

# What would falsify this

A row drawn as corrected whose call failed because the site or the code did, or a red row
whose call a guardrail refused as sent.

# What was rejected

**Reading the error text in the browser.** A list of phrases that mean "the model sent it
wrong" breaks the first time a message is reworded, and the browser cannot tell a site's
refusal from a guardrail's.

**Refusals as ordinary outputs.** Protocol 1.2.1 does this for the repetition guard. Here
it would change what the model reads, a result instead of a failed call, and a
`ModelRetry` that stops being one stops counting against the tool's retry budget, which
ends a loop.

**Every error as corrected unless marked a failure.** A failure nobody marked would read
as the model's mistake. Failure stays the default, and each correction says it is one.
