---
type: Backlog
title: The e2e specs follow the single agent
description: The pipeline-era UAT and journey specs were retired and apps/web/e2e/feature/ was rewired to the 13 active single-agent and Explore mock arcs; record the turn-driving feature specs in one short targeted QA run on cedar, then replay the suite offline.
tags: [testing, e2e, recording, single-agent]
generated: { by: claude-code/opus-5.5, at: 2026-12-04T00:00:00Z }
status: proposed
---

# The e2e specs follow the single agent

## Retired vs rewired

The fourteen pipeline-era `apps/web/e2e/uat/` specs and four `apps/web/e2e/journey/` specs
(which relied on 38 removed mock arcs and 42 deleted pipeline testids) were retired; the
`docs/knowledge/uat/flows-*.md` tables remain active as the live-model UAT eval corpus.

The `apps/web/e2e/fixtures/arcs.ts` union now matches `strategist_scripted/models/registry.py`
1-to-1 (13 single-agent and Explore arcs), core UI checks (work lines, turn summary, follow-up
rows, Settings usage/raw toggles, CSV export, memory persistence, 1024 px layout and a11y) now
live in `apps/web/e2e/feature/single-agent-surfaces.spec.ts`, and the six turn-driving
`feature/` specs (`auto-build.spec.ts`, `chat.spec.ts`, `execution-phase.spec.ts`,
`thread-surgery/branching.spec.ts`, `thread-surgery/reverting.spec.ts`, `user-data.spec.ts`)
were rewired to `single-build` and `LAYOUTS.singleBuild`.

## Done when

`scripts/e2e-wire.sh record --test` has recorded the turn-driving `feature/` specs on QA
from `cedar` in one targeted run, and `yarn test:e2e` replays the full `feature/` suite offline.
