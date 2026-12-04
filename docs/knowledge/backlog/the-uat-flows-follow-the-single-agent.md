---
type: Backlog
title: The UAT flows follow the single agent
description: The UAT flows still expect cards, rows and labels only the deleted pipeline drew (the evidence card, the proposal card, the requirement card, the Planning and Checking groups); rewrite each flow's expectations from the single agent's facts, rows and check, and drop the flows whose feature is gone.
tags: [uat, flows, single-agent]
generated: { by: claude-code/opus-5.5, at: 2026-12-05T00:00:00Z }
status: proposed
---

# The UAT flows follow the single agent

## What is stale

The flows were written and measured on the multi-agent pipeline, which is deleted
([the single agent is the only Build agent](../decisions/the-single-agent-is-the-only-build-agent.md)).
These flows expect a card, a row or a label the web no longer draws, or a step the agent no
longer takes:

- `flows-verification.md`: V1 and V6 (the evidence card), V2 and V4.
- `flows-strategy-exceptions.md`: N7 (the proposal card), N14 (the requirement card), N2, N3,
  N4 and N12.
- `flows-strategy-standard.md`: S2, S9 and the introduction.
- `flows-layout-access.md`: L1 to L5 and the introduction.
- `flows-settings-account.md`: A1, A2 and the introduction.
- `flows-first-run.md` F8 and F10, `flows-resilience.md` R4 and R6, `flows-composer.md` C2,
  `flows-eda.md` E2, `flows-gene-sets-exports.md` G2, `flows-memory-notes.md` M5 and
  `flows-dry-uat.md` U1, U7 and UD4.
- `exit-criteria.md` and `index.md`, which name those flows.

## Change

Rewrite each expectation from what the single agent shows: the facts part's root count, the
rows under the reply (`data-follow-ups`) and `check_strategy`'s summary. Delete N7 and N14 and
the evidence card's flows, whose feature is gone, with their lines in `index.md`.

## Done when

No flow expects a part, a testid or a label the web no longer draws, and each rewritten flow
is measured once on QA.
