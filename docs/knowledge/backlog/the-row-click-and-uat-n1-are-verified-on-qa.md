---
type: Backlog
title: The row click and uat N1 are verified on QA
description: No Playwright test clicks a follow-up row and checks the next turn, and the uat N1 flow was never replayed on the single agent; add the row test, record it with N1 in one targeted QA run, and replay both offline.
tags: [testing, e2e, rows, single-agent]
generated: { by: claude-code/opus-5.5, at: 2026-12-04T00:00:00Z }
status: proposed
---

# The row click and uat N1 are verified on QA

`apps/web/e2e` has no test that clicks a row under a reply. The unit and integration tiers
cover `apply_row` and the row's measured count, but not the browser's round trip: the click
sends the row's words and its `rowId`, the next turn applies the stored row, and the facts show
the count before and after.

The uat N1 flow (`docs/knowledge/uat/flows-strategy-exceptions.md`) has a mock-stack spec in
`apps/web/e2e/uat/strategy-exceptions.spec.ts` that was never replayed against the single
agent.

## Done when

A spec clicks a row and asserts the next turn's facts, it and N1 are recorded with
`scripts/e2e-wire.sh record --test` in one run on QA, and both replay offline.
