---
type: Backlog
title: The e2e specs follow the single agent
description: Every chat recording was made on the pipeline's mock arcs, and fifteen specs still read cards and testids only the pipeline drew; rewire each to the single agent's facts and rows, record them in one targeted QA run, then replay the suite offline.
tags: [testing, e2e, recording, single-agent]
generated: { by: claude-code/opus-5.5, at: 2026-12-04T00:00:00Z }
status: proposed
---

# The e2e specs follow the single agent

## Deleted

These covered a card only the pipeline drew, so they went with it, with their recordings:

- `apps/web/e2e/uat/requirement-withdrawal.spec.ts` (N14, the requirement card).
- `V1 - The evidence card of a build` in `apps/web/e2e/uat/verification.spec.ts`.
- `N7 - A declined offer is not taken by a later bare yes` in
  `apps/web/e2e/uat/strategy-exceptions.spec.ts` (the proposal card).

## Rewire, then record

The scripted mock now drives single-agent and Explore arcs only, so no chat recording made on
the pipeline's arcs replays. These specs also read testids the web no longer draws
(`data-evidence-card` and its `evidence-*` rows, `proposal-card`, `data-sub-agent-call`,
`trace-group-label` and `trace-group-state`, `facts-param`, `facts-gap`, the Planning and
Checking labels):

- `apps/web/e2e/fixtures/build-checks.ts` (`expectEvidence`, `expectNoCheckFailed`,
  `controlsCaveat`) and `apps/web/e2e/fixtures/arcs.ts` (the `proposal` arc).
- `apps/web/e2e/feature/thread-surgery/branching.spec.ts`.
- `apps/web/e2e/uat/composer.spec.ts`, `cross-site.spec.ts`, `eda.spec.ts`, `faults.spec.ts`
  (FND-2, FND-6), `first-run.spec.ts` (F8, F10, R6), `gene-sets-exports.spec.ts`,
  `layout-access.spec.ts` (L2, L4), `memory-notes.spec.ts`, `settings-account.spec.ts` (A1),
  `strategy-exceptions.spec.ts` (N2, N10, N12), `strategy-standard.spec.ts` (S1),
  `user-datasets.spec.ts` (UD1) and `verification.spec.ts` (V2, V4).

Explore's replies end on rows too: a build row per reading and the questions of
`suggest_questions`, in place of the Build it button (`build-offer`) and the readings card. No
spec reads either, and every Explore-arc recording needs a new take with the others.

Read the build from the facts part's root count and the rows (`data-follow-ups`) instead of
the evidence card, and a check from `check_strategy`'s summary. Every other chat spec needs a
new recording too, because its arc changed.

## Done when

`scripts/e2e-wire.sh record --test` has recorded each rewired spec and every chat spec on QA in
one batched run, and `yarn test:e2e` replays the whole suite offline.
