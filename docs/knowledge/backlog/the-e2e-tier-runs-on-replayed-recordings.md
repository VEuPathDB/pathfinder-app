---
type: Backlog
title: The e2e tier runs on replayed recordings
description: The committed recordings are the five-site build 71 set; the suite is recorded again on the portal and six component sites at QA build 72 with veupathdb-py 0.9.0b25, then the replay misses and the tests that fail against QA are worked, then E2E_ENABLED.
tags: [testing, e2e, ci, qa, recording]
generated: { by: claude-code/opus-5.5, at: 2026-11-23T00:00:00Z }
status: proposed
---

# The e2e tier runs on replayed recordings

CI runs recorded tests only
([CI runs recorded tests only](../decisions/ci-runs-recorded-tests-only.md)). The
replay tier is built ([E2E replays recorded WDK](../decisions/e2e-replays-recorded-wdk.md)),
and `ci.yml` runs its build and shard jobs only when the repository variable
`E2E_ENABLED` is `true`, which it is not: `apps/web/e2e/wire/` holds the first set: 160 tests recorded on QA PlasmoDB build 71 with veupathdb-py 0.9.0b22, one new sign-in per test.
From outside the VEuPathDB network the QA sites answer every service call with a 307 to
the pre-release login, so the recordings reach QA from cedar, or through an HTTP proxy on
cedar (`WIRE_UPSTREAM`).

**The work that remains:**

- Record the whole suite again (`scripts/e2e-wire.sh record --all`) on the portal and the
  six component sites at QA build 72, with the pins the stack now takes (veupathdb-py
  0.9.0b25, veupathdb-mcp 0.9.0b31), and commit that set. The committed set was recorded on
  five sites at build 71 with 0.9.0b22, and a record run of 0.9.0b22 or 0.9.0b23 left the
  stack recording unwritten.
- Read the replay misses of that set. Before 0.9.0b24 a combine read the search list only
  once per process, so 47 of 61 replay failures were that one read; what remains after it
  is not measured yet.
- The tests that failed against QA on the last full record run (0.9.0b23): E2 (QA answers
  500 on the comparison step's standard report), FND-4, F10, L5, S6, UD1, the UNION build,
  the branch of a branch, X5 (no response in 15 s), and V4, X1, X4 and the organism-universe
  test, which timed out writing their recordings before the 60 s control timeout.
- Set `E2E_ENABLED` to `true` once the suite passes on replay alone, and read the first
  runs.
- Lift the five api tests that skip on the two states QA does not hold on request, a
  cached AI expression summary and a crashed VDI import, when the client library records
  them (`veupathdb-py: docs/knowledge/backlog/two-states-qa-does-not-hold-on-request-are-recorded.md`).
