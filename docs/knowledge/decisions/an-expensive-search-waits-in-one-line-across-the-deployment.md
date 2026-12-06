---
type: Decision
title: An expensive search waits in one line across the deployment
description: A High Speed SNP search, or the count of a search this process marked slow, holds the tool server's Postgres advisory lock per site for as long as its request runs, so the api, the worker and the served tool server send one of them to a site at a time; a turn, a durable body and a served tool call each send one search per site at a time; a wait says "Waiting for <site>" on the call that waits, on the turn or on the task; a tool's read budget bounds each request from its send. A per-process line, a refusal at the limit, a budget over a whole read and Redis were rejected.
tags: [wdk, load, searches, postgres]
generated: { by: claude-code/opus-5.5, at: 2026-10-09T00:00:00Z }
verified: { by: claude-code/opus-5.5, at: 2026-12-01T00:00:00Z }
status: stable
---

# What was decided

`veupathdb-py` puts every request that runs a search through three lines: the line of
its turn on its site, a gate the host installs, and the site's per-process slots
(`veupathdb-py: docs/knowledge/decisions/a-search-waits-in-line-and-the-host-owns-the-gate.md`).
The gate that spans processes is the tool server's
(`veupathdb-mcp: docs/knowledge/decisions/an-expensive-search-holds-one-line-on-the-database.md`),
and every process installs the same one, so every process takes the same lock.

**The turn.** `run_turn` runs every turn (a message, a completion turn, the chat
debugger) under `services/search_waits.researcher_search_turn`, a client `search_turn`;
`TurnJobContext.restore` runs every durable body under one; the served tool server runs
each tool call under one. Other researchers' turns are not slowed by it.

**The deployment line.** The api and the worker call
`veupathdb_mcp.search_line.install_search_line(database_url, runs_on_the_deployment_line)`
at startup. A request whose searches include one of `HIGH_SPEED_SNP_SEARCHES`, or a count
of a search `slow_searches` marked slow on that site (a report of kind `report`, the
request the mark is measured on), holds the lock `wdk-expensive-search:<site>` for
as long as its request runs, on a connection of its own, so it holds no connection of
the application's pool. The served tool server installs it on the database its index
uses. The most line connections a process opens is one per site with an expensive search
in flight or queued.

**Order.** Postgres grants the lock to its waiters in the order they asked (measured in
the tool server's integration suite), and each process queues its own requests first come
first served, so a process with many waiters does not overtake another process's waiter.

**A reading's budget starts at the send.** Each reading of a bind has
`MEASUREMENT_BUDGET_SECONDS` once its report is sent (`count_search_answer` hands the
budget to the client), so a bind whose readings wait for each other in the turn's line
measures the same readings as one that does not. A turn cannot wait forever: every
request ahead of it in either line is bounded by the client's timeout and is not sent
again.

**A tool's read budget starts at each send.** `ai/capabilities/site_reads.read_in_time`
runs a read under the client's `send_budget`, so each request the read sends has the
tool's budget (`READ_DEADLINE_SECONDS` for a sample, a column or a count) from its send,
and the time it waits in the turn's line, at the gate, in the site's slots, in the
strategy line or for a write on the same login is not counted. A request past its budget
is the failed call "no answer within N s"; a read whose requests the site all answered
in time is never failed for the time it waited behind other requests. The same holds
for the turn end's rename of the WDK strategy (`WDK_RENAME_SECONDS`) and for a reading's
check against the site (`CHECK_BUDGET_SECONDS`); a write's retry backoff falls outside
the bound.

**What the researcher sees.** A search that waits five seconds says "Waiting for <site
name>" (the site list's `name`, such as PlasmoDB) until it starts. Inside a tool call the
words ride that call's work line (`WorkLine.waiting`), found by the call id the tool runs
for (`platform/running_call.py`, set around every tool's execution), and the web draws them
on that line in place of its seconds (`ai/conversation/line_waits.py`). Outside any call,
as when a clicked row is applied, the turn writes a `data-turn-status` part with the words
and an empty one when the search starts, and the status line shows the notice in place of
the phase name while it stands. A durable body writes the same words on its own
task progress, at the percent it last reported, and its last message again when the search
starts. `strategist_wdk_search_wait_seconds{site,kind}` counts every wait by line
(`turn`, `site`, `expensive`), with a site outside the loaded list counted as `other`.

# What was rejected

- **A per-process line only.** The api, the worker and the worker's concurrent turns
  each have their own; a per-process line bounds each process and not the site.
- **A refusal at the limit.** A researcher would see an error for load another
  researcher caused. A wait costs time and nothing else.
- **Redis.** Postgres is the only broker this deployment runs; an advisory lock is what
  the database already offers.
- **A search marked slow holding the line on every request that names it.** The client
  counts a read of a strategy or a step as a search, so a canvas save's reads and the
  canvas count's reads of a tree that names a marked search ran one at a time, and a save
  on PlasmoDB QA took 26 to 33 seconds. Two concurrent reads of one QA strategy finished
  together in 1.2 to 1.5 seconds, and in 2.06 to 2.49 seconds once its search was marked.
  A High Speed SNP search still holds the line on every request.
- **A budget over the whole read.** `asyncio.wait_for` around a read of many requests
  counted the time each request waited in these lines, so a sample of a step whose site
  answered every request it was sent failed before its second window was sent.
- **A Strategist copy of the line.** The served tool server is a process of the same
  deployment and cannot import Strategist; one implementation in the tool server keeps
  the lock name and its behaviour the same in every process.
