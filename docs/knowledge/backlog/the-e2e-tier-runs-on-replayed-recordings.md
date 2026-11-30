---
type: Backlog
title: The e2e tier runs on replayed recordings
description: The suite is recorded on the portal and six component sites at QA build 72 (183 of 189 pass against QA, 166 of those replay clean); the two library releases are taken, ten tests are recorded again, then E2E_ENABLED.
tags: [testing, e2e, ci, qa, recording]
generated: { by: claude-code/opus-5.5, at: 2026-11-23T00:00:00Z }
status: proposed
---

# The e2e tier runs on replayed recordings

CI runs recorded tests only
([CI runs recorded tests only](../decisions/ci-runs-recorded-tests-only.md)). The
replay tier is built ([E2E replays recorded WDK](../decisions/e2e-replays-recorded-wdk.md)),
and `ci.yml` runs its build and shard jobs only when the repository variable
`E2E_ENABLED` is `true`, which it is not: `apps/web/e2e/wire/` holds 183 tests recorded on 2026-11-30 at QA build 72 (the portal and six component sites) with veupathdb-py 0.9.0b26 and veupathdb-mcp 0.9.0b32.
From outside the VEuPathDB network the QA sites answer every service call with a 307 to
the pre-release login, so the recordings reach QA from cedar, or through an HTTP proxy on
cedar (`WIRE_UPSTREAM`).

**The work that remains:**

- Take veupathdb-py 0.9.0b27 (a read sent before an unrelated write it followed in its
  recording is answered; the EDA study list is answered from any recording; a test the
  recorder drops keeps the reads every test is answered from) as the wdk-wire image ref
  in `docker-compose.e2e.yml`, and veupathdb-mcp 0.9.0b33 (a control run's internal
  strategy carries the caller's name alone) as the api pin and both compose build contexts.
- Record these tests again after the two releases: `uat/verification.spec.ts:278`, `:344`,
  `:482` (V2, V3, V5), `uat/first-run.spec.ts:743` (F11), `uat/faults.spec.ts:223`
  (FND-2) and `uat/layout-access.spec.ts:271` (L5) for the internal strategy name;
  `uat/eda.spec.ts:206` (E1) for the PlasmoDB study list; `uat/strategy-exceptions.spec.ts:214`
  (N3) for the *Plasmodium adleri* G01 organism count; `uat/strategy-standard.spec.ts:499`
  (S14) for the expanded transcript record type; and `uat/first-run.spec.ts:462` (F6). The
  first nine send a read the app holds for the process, first sent at record time in a
  test the recorder dropped.
- F6: its recording holds no sample of the root, which VERIFY reads in replay and in the
  same build of R6 and S11; the cause is not established offline.
- R6 sent its strategy rename in one full replay and not in two runs of it alone; the
  rename races the end of the test.
- The tests that fail against QA on the build 72 record run: E2 (QA answers 500 on the
  comparison step's standard report), FND-4, F10, UD1, V4 and X5.
- Set `E2E_ENABLED` to `true` once the suite passes on replay alone, and read the first
  runs.
- Lift the five api tests that skip on the two states QA does not hold on request, a
  cached AI expression summary and a crashed VDI import, when the client library records
  them (`veupathdb-py: docs/knowledge/backlog/two-states-qa-does-not-hold-on-request-are-recorded.md`).
