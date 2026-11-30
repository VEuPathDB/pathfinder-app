---
type: Backlog
title: The e2e tier runs on replayed recordings
description: The first recordings are committed; a search count binds a different organism in replay than when recorded, so 60 recorded tests fail on replay, 22 tests do not pass against QA, and the portal and fungidb are out of the e2e set.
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

- **A recorded count is sent with another organism in replay.** 47 of the 60 recorded tests
  that fail on replay send a `GenesWithSignalPeptide` (and `GenesByTransmembraneDomains`)
  standard report whose `organism` is the whole tree where the recording holds the site
  organism. Two replays of two recordings passed 128 and 101 tests, so the binding depends
  on the run, which is a bug in the app or the scripted model, not in the wire. Find what
  decides it, fix it, and record again.
- **The other replay misses:** a VDI dataset read, a strategy read and delete whose id the
  recording minted, a step name, `signalp_version`, and four deletes or binds answered 500
  or 503 in replay.
- **22 tests do not pass against QA**, so nothing records them:
  - E2 (and the EDA tests after it): QA answers 500 on the standard report of the
    comparison's step.
  - FND-4: the structure of a cross-organism INTERSECT is accepted, and the reply refuses
    it later. With the values QA serves, `cross_organism_refusal` refuses it, so the turn
    hands the guard another scope; read the turn's spec.
  - X1 to X3, F2, N9 and the organism-universe test on the named sites; M1, A6, N8, S10,
    S13, S14, UD1, V4, V5, V7 and the attachment reader test.
- Put the portal and fungidb back in `e2e-sites.yaml` when their QA sites answer, rebuild
  the catalogs and record the whole suite again, since the default site changes what
  every spec reads; the specs that skip on `servesSite` then run.
- Set `E2E_ENABLED` to `true` once the suite passes on replay alone, and read the first
  runs.
- Lift the five api tests that skip on the two states QA does not hold on request, a
  cached AI expression summary and a crashed VDI import, when the client library records
  them (`veupathdb-py: docs/knowledge/backlog/two-states-qa-does-not-hold-on-request-are-recorded.md`).
