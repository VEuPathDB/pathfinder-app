---
type: Backlog
title: A join under a saved-strategy branch is not measured
description: A combine added above a step that is the secondary input of a combine carrying expanded_strategy_id may land inside the nested saved strategy on the site; no test or live run has measured where it lands.
tags: [eda, strategy, operations, saved-strategy]
generated: { by: claude-code/opus-5.5, at: 2026-10-12T00:00:00Z }
status: proposed
---

# A join under a saved-strategy branch is not measured

The agent's `apply_operations` can add a combine above any step the strategy holds, a step
inside an inserted saved strategy included. When the joined step is the secondary input of a
combine that carries `expanded_strategy_id`, the push (`services/strategies/_wdk_step_calls.py`,
`step_push_planner.py`) writes that input as a nested strategy. No operation moves the mark,
so the new combine may be written inside the nested strategy. The counts would be right and
the grouping on the site wrong. This is a reading of the code, with no measured tree.

**To do.** Insert a saved strategy, add a combine above a step inside it with
`apply_operations`, read the WDK step tree, and write the six headings from
what the site returns. Fix where the mark is carried if the grouping is wrong.
