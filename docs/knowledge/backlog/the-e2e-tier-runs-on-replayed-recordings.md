---
type: Backlog
title: The e2e tier runs on replayed recordings
description: The suite is recorded on the portal and six component sites at QA build 72; on veupathdb-py 0.9.0b27 and veupathdb-mcp 0.9.0b33, 166 of 189 tests replay clean; the stale and missing recordings are made again, then E2E_ENABLED.
tags: [testing, e2e, ci, qa, recording]
generated: { by: claude-code/opus-5.5, at: 2026-11-23T00:00:00Z }
status: proposed
---

# The e2e tier runs on replayed recordings

CI runs recorded tests only
([CI runs recorded tests only](../decisions/ci-runs-recorded-tests-only.md)). The
replay tier is built ([E2E replays recorded WDK](../decisions/e2e-replays-recorded-wdk.md)),
and `ci.yml` runs its build and shard jobs only when the repository variable
`E2E_ENABLED` is `true`, which it is not: `apps/web/e2e/wire/` holds the tests recorded on 2026-11-30 at QA build 72 (the portal and six component sites) with veupathdb-py 0.9.0b26 and veupathdb-mcp 0.9.0b32.
From outside the VEuPathDB network the QA sites answer every service call with a 307 to
the pre-release login, so the recordings reach QA from cedar, or through an HTTP proxy on
cedar (`WIRE_UPSTREAM`).

**The work that remains:**

On veupathdb-py 0.9.0b27 and veupathdb-mcp 0.9.0b33 the set replays 166 of 189 tests
clean. The 23 that do not:

- Stale: the internal control strategy now carries its caller's name alone, so V2, V3
  (`uat/verification.spec.ts:278`, `:344`), F11 (`uat/first-run.spec.ts:743`),
  FND-2 (`uat/faults.spec.ts:231`) and L5 (`uat/layout-access.spec.ts:272`) are recorded
  again.
- No recording holds a read the app keeps for the process: E1 (`uat/eda.spec.ts:206`,
  which also unblocks E3, E4, E8, FND-11 and
  `feature/thread-surgery/eda-branching.spec.ts:79`), N3
  (`uat/strategy-exceptions.spec.ts:214`) and S14 (`uat/strategy-standard.spec.ts:499`).
  The api keeps a study's detail and its unfiltered entity counts for the process
  (`services/eda/catalog.py`), so a test recorded after another read them holds neither;
  the next veupathdb-py answers both from any recording and keeps them in the stack when
  their test is dropped. E1 is recorded again after the pin moves, because no recording of
  the build 72 set holds `GET /eda/studies/STUDY_49781e8c33`.
- V4 (`uat/verification.spec.ts:393`) and V5 (`:482`): QA did not answer some requests of
  the controls separation in the record run, so the run skipped those candidates, and a
  replay answers them and takes another path. The next veupathdb-py refuses to write a test
  in which a request had no answer from the site, and keys a combine step by the tree it is
  placed in, so the answers of five concurrent intersections are not swapped. Both are
  recorded again after the pin moves.
- Not recorded, because they failed against QA in the record run: E2 (QA answered 500 on
  the comparison step's standard report), FND-4 (`uat/faults.spec.ts:346`), F10
  (`uat/first-run.spec.ts:678`), UD1 (QA holds the upload as a failed install) and X5
  (`uat/cross-site.spec.ts:247`).
- F6 (`uat/first-run.spec.ts:462`): its recording holds no sample of the root, which
  the deleted verification pass read in replay and in the same build of R6 and S11; the cause is not
  established offline.
- R6 (`uat/first-run.spec.ts:887`) and the drug-targets journey
  (`journey/plasmodium-drug-targets.spec.ts:19`): a test now waits for its turns before its
  recording closes (`fixtures/turns-settled.ts`), and both pass alone, but under four
  workers a turn sends one strategy rename more or fewer than its recording. Their
  recordings were made while the turn end put the placeholder name back on WDK; every
  push now sends the thread's name (`naming.name_the_push`) and the turn end writes WDK
  only with a title, so both are recorded again with the wait, in the full re-record
  that clears the placeholder from every cassette (`NAMES_CHECKED_FROM`).
- A record run through the proxy on cedar needs a link that holds each request under the
  identity read's 10 second limit; the global setup's account read fails otherwise.
- Set `E2E_ENABLED` to `true` once the suite passes on replay alone, and read the first
  runs.
- Lift the five api tests that skip on the two states QA does not hold on request, a
  cached AI expression summary and a crashed VDI import, when the client library records
  them (`veupathdb-py: docs/knowledge/backlog/two-states-qa-does-not-hold-on-request-are-recorded.md`).
