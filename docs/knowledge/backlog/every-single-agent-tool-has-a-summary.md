---
type: Backlog
title: Every single-agent tool has a summary
description: Seven tools the single agent or Explore holds write no tool summary, so their trace rows show no line; give each one, then restore the test that every held tool writes one.
tags: [tools, trace, single-agent, explore]
generated: { by: claude-code/opus-5.5, at: 2026-12-04T00:00:00Z }
status: proposed
---

# Every single-agent tool has a summary

A trace row reads its line from the call's `data-tool-summary` part. The test that held every
agent's tools to one (`test_tool_summaries.py`) checked the pipeline's roles and was removed with
them. Run over the single agent, Explore and the auditor, it finds seven tools that write none:
`ask_to_read_the_account`, Explore's `search_for_searches`, `check_strategy`,
`adopt_separating_strategy`, `insert_saved_strategy`, `undo_last_change` and
`suggest_next_steps`.

## Done when

Each of the seven writes a summary through `with_summary`, and the test is back over the
agents that exist.
