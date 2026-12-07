---
type: Decision
title: A run's prompt only grows
description: Within one agent run each request extends the one before it, so the provider's prompt cache reuses it; the instructions name no budget, the open rows are the ones offered before the turn, a section a tool call changes follows the call as a system note, the history is compacted only when it passes the model's target, and every tool stays listed. A live spend meter, a ceilings section, rows re-announced mid-turn, a digest per request, re-rendered state sections and a tool list cut by state were rejected.
tags: [models, caching, cost, instructions]
generated: { by: claude-code/opus-5, at: 2026-10-04T00:00:00Z }
status: stable
---

# What was decided

A run's instructions name no spend and no countdown, so they read the same for every request
of the run. The hard stop in `ai/lead/turn_budget.py` ends a run that reaches its limit. One
section, `pinned_limit_warning`, is empty until the run reaches 72 requests or 72 tool calls,
and from then on reads one fixed sentence (8 tool calls left, write the answer now), so it is
appended once and every later request extends the one before it. The runtime's compaction
(`assistant_core.conversation.history.context_compaction`) rewrites the history only when it
passes the model's target, so the requests between two compactions extend each other exactly
([a thread carries its model history](a-thread-carries-its-model-history.md)). A past call to a
tool the request does not offer is sent as text, the same way on every request.

The single agent and Explore register every pinned section with pydantic-ai's
`agent.instructions(name=..., on_change="append")` (`ai/single/agent.py`,
`ai/explore/explore_agent.py`): a run sends the prefix its first request read, and a section a
tool call changes, such as the EDA sheet a study opens, follows as a system note in the
history. The open-rows pin of the single agent reads the rows offered before the turn began
(`LeadDeps.rows_at_start`), so a `suggest_next_steps` call never changes it within the turn;
the next turn's instructions list the new rows. Explore has no rows pin. Every tool stays on every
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

- **A section naming the run's ceilings from the first request.** It told the model to count
  its calls, which it cannot steer by. A run near the limit still needs to be told to answer,
  so the one warning arrives at 72 and does not count down. The harness's `WarnNearLimits`
  counts model requests only, and a turn can make many tool calls in one request.
- **Rows re-announced after `suggest_next_steps`.** The model read the appended rows note as
  new input and wrote a second reply after the rows.
- **A spend meter that moves on every request.** The model can count its own
  calls, the token ceiling is not the one that binds, and a line that changes
  before the history leaves no request a prefix to reuse.
- **Digesting one more result on every request.** It rewrites an earlier message
  each time. The elision that did this was replaced by compaction, which rewrites the history
  once when it passes its target and then lets it grow again.
- **State sections re-rendered on every request.** A section a tool call changes in the
  middle of a run changes the instructions before the history with it.
- **A tool list cut by the turn's state.** Tools come first in a request, so a
  gate that removed them rewrote every request after a classification.
