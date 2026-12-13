---
type: Backlog
title: Update uat-v5-plasmodb for direct separation adoption
description: Shipped eval case uat-v5-plasmodb and its unit tests still expect adopt_separating_strategy to pause on an approval card on an empty conversation, while restores.py now gates adoption via ask_before_replacing only when overwriting an existing non-empty strategy.
tags: [evals, separation, uat]
generated: { by: antigravity, at: 2026-12-13T00:00:00Z }
status: proposed
---

# Update uat-v5-plasmodb for direct separation adoption

## What happens

`apps/api/src/strategist/evals/corpus/uat-v5-plasmodb.json` still expects `adopt_separating_strategy` to emit an approval card (`"card": "adopt_separating_strategy", "accept": false`) and end with `buildsStrategy: false`. However, `adopt_separating_strategy` in `apps/api/src/strategist/ai/single/restores.py` now delegates gating to `ask_before_replacing` in `apps/api/src/strategist/ai/single/replacing.py`, which returns immediately without raising `ApprovalRequired` when the conversation holds no existing strategy steps. Both `test_a_case_is_graded_on_the_end_it_shows.py` and `test_a_case_states_how_it_runs.py` lock in the legacy expectation.

## Done when

1. Decide whether `uat-v5-plasmodb.json` should seed a non-empty strategy before separation (so `ask_before_replacing` fires and can be declined) or expect direct adoption on an empty conversation (`buildsStrategy: true`).
2. Update `apps/api/src/strategist/evals/corpus/uat-v5-plasmodb.json`, `apps/api/src/strategist/tests/unit/evals/test_a_case_is_graded_on_the_end_it_shows.py`, and `apps/api/src/strategist/tests/unit/evals/test_a_case_states_how_it_runs.py` together.
3. Verify with `pytest src/strategist/tests/unit/evals/ -n 4` and one live `--via-worker` run of `uat-v5-plasmodb`, then delete this item and its `backlog/index.md` entry.
