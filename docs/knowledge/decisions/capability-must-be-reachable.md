---
type: Decision
title: A capability is not shipped until the model can find it
description: Phase 2b scoring was already built and registered; what was missing was any path from the unscored tool to it, plus a test that it stays reachable.
tags: [agents, experiments, tooling]
generated: { by: claude-code/opus-5, at: 2026-08-09T00:00:00Z }
verified: { by: claude-code/opus-5, at: 2026-08-09T00:00:00Z }
status: stable
---

# What was already there

The backlog carried "Phase 2b (controls/MCC scoring) not built". It was built:

- `services/experiment/metrics.py` computes MCC from TP/FP/TN/FN.
- `services/experiment/scored_comparison.py` runs each variant as a scored experiment against a saved control set and ranks by an objective (`mcc`, `balanced_accuracy`, `f1`, `precision`, `sensitivity`).
- `ai/tools/standalone/scored_comparison.py` exposes `compare_variants_scored`, registered on the single agent.
- The frontend renders `DataScoredComparison.tsx`, with tests.

Fourteen tests covered it and passed.

# The real gap

A tool the model never selects is not a shipped capability, and tool descriptions are the only place an agent learns what exists. `compare_search_variants` said it "does NOT score or pick a winner" and stopped there, never naming the tool that does. An agent reading it learned scoring was unavailable, not that a scored counterpart was one call away.

It now points at `compare_variants_scored` and says when to prefer each.

# Why reachability gets its own tests

Every unit test of `compare_variants_scored` keeps passing if the `Tool(...)` line is deleted from the agent. The capability becomes unreachable in production while the suite stays green, which is the worst shape a regression can take.

`test_the_single_agent_holds_every_tool_of_a_build_turn` asserts the agent's whole tool list,
so the scored tool, `build_control_set` and `list_control_sets` (the scored tool takes a
`control_set_id`, so it is useless without a way to obtain one) stay registered together.

# Anchor

The tool list of `ai/single/tools.py` and the docstring of `compare_search_variants`
(`ai/tools/standalone/variant_comparison.py`). Guarded by `tests/unit/ai/test_single_agent.py`.
