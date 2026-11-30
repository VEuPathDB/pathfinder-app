---
type: Backlog
title: The e2e tier runs on replayed recordings
description: The suite is recorded on the portal and six component sites at QA build 72 (183 of 189 pass against QA, 149 of those replay clean); the replay misses and the tests that fail against QA are worked, then E2E_ENABLED.
tags: [testing, e2e, ci, qa, recording]
generated: { by: claude-code/opus-5.5, at: 2026-11-23T00:00:00Z }
status: proposed
---

# The e2e tier runs on replayed recordings

CI runs recorded tests only
([CI runs recorded tests only](../decisions/ci-runs-recorded-tests-only.md)). The
replay tier is built ([E2E replays recorded WDK](../decisions/e2e-replays-recorded-wdk.md)),
and `ci.yml` runs its build and shard jobs only when the repository variable
`E2E_ENABLED` is `true`, which it is not: `apps/web/e2e/wire/` holds 172 tests recorded on 2026-11-30 at QA build 72 (the portal and six component sites) with veupathdb-py 0.9.0b25.
From outside the VEuPathDB network the QA sites answer every service call with a 307 to
the pre-release login, so the recordings reach QA from cedar, or through an HTTP proxy on
cedar (`WIRE_UPSTREAM`).

**The work that remains:**

- The replay misses of the build 72 set (32 of the 183 recorded tests fail on replay):
  - step deletes and strategy writes whose step ids are the ones the recording minted
    (34 deletes, 10 strategy creates);
  - a VectorBase `GenesByTransmembraneDomains` standard report sent with the search's
    defaults (the whole organism tree, 0 to 0) where the recording holds the seed values
    (Anopheles gambiae PEST, 2 to 99), the binding the five-site set lost on PlasmoDB;
  - nine `GET /app` session inits with no recording;
  - five GO typeahead binds whose context values differ, a VDI dataset read, and two
    conversation deletes answered 503.
- The tests that fail against QA on the build 72 record run: E2 (QA answers 500 on the
  comparison step's standard report), FND-4, F10, UD1, V4 and X5.
- Set `E2E_ENABLED` to `true` once the suite passes on replay alone, and read the first
  runs.
- Lift the five api tests that skip on the two states QA does not hold on request, a
  cached AI expression summary and a crashed VDI import, when the client library records
  them (`veupathdb-py: docs/knowledge/backlog/two-states-qa-does-not-hold-on-request-are-recorded.md`).
