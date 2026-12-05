---
type: Decision
title: A run's prompt only grows
description: Within one agent run each request extends the one before it, so the provider's prompt cache reuses it; the instructions name ceilings, not spend, a section a tool call changes follows the call as a system note, old results are digested in blocks, and every tool stays listed. A live spend meter, a digest per request, re-rendered state sections and a tool list cut by state were rejected.
tags: [models, caching, cost, instructions]
generated: { by: claude-code/opus-5, at: 2026-10-04T00:00:00Z }
status: stable
---

# What was decided

A run's instructions name its ceilings, not what it has spent
(`ai/agents/_instructions.pinned_run_budget`), so they read the same for every
request of the run. The runtime digests old tool results in whole blocks
(`assistant_core/conversation/history/elision.py`, `ELIDE_BLOCK`), so the requests
between two blocks extend each other exactly.

The single agent and Explore register every pinned section through the runtime's
`StableInstructions` (`ai/single/agent.py`, `ai/explore/explore_agent.py`): a run reads each
section as it stood at the run's first request, and a section a tool call changes, such as
the rows `suggest_next_steps` stores or the EDA sheet a study opens, follows that call's
result as a briefing update, a system note in the history. Every tool stays on every
request: a tool that cannot run now refuses the call. The sweep's step
id is checked in `sweep_can_run` rather than narrowed in its schema.

# Why

OpenAI's GPT-5.6 models write one cache breakpoint at the end of each request and
reuse a cached prefix only at a message boundary whose whole prefix is unchanged,
tools and instructions first. A write costs 1.25 times the input rate and a read
0.1 times. On the 19 benchmark conversations the build agents of that time read 32,402
cached tokens of 6,438,027, because every request changed its spend
line and digested one more earlier result: the input cost $2.37, more than the
$1.94 it costs with no cache at all. Without those two changes the same requests
cost about $1.59.

# What was rejected

- **A spend meter that moves on every request.** The model can count its own
  calls, the token ceiling is not the one that binds, and a line that changes
  before the history leaves no request a prefix to reuse.
- **Digesting one more result on every request.** It rewrites an earlier message
  each time. A block bounds the whole results kept to the recent pairs plus one
  block.
- **State sections re-rendered on every request.** A section a tool call changes in the
  middle of a run changes the instructions before the history with it.
- **A tool list cut by the turn's state.** Tools come first in a request, so a
  gate that removed them rewrote every request after a classification.
