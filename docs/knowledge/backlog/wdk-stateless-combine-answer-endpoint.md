---
type: Backlog
title: Move draft combines onto WDK stateless combine answer endpoints
description: The WDK team is planning stateless AnswerService endpoints including combines; once they ship, migrate draft probing and local arithmetic in draft_probe.py, reading_count.py, and row_counts.py onto those endpoints.
tags: [wdk, answer-service, draft, counts]
generated: { by: antigravity, at: 2026-12-10T00:00:00Z }
status: proposed
---

# Move draft combines onto WDK stateless combine answer endpoints

## What happens today

Strategist probes candidate single searches without saving steps through stateless `AnswerService` endpoints (`/reports/standard` and `/columns/*/reports/byValue`), and evaluates boolean draft combines locally in Python up to `READ_CAP` (50,000 records). When a step exceeds 50,000 records or a draft includes a transform, Strategist falls back to temporary WDK step materialization to obtain exact counts.

This split exists across three service and tool modules:

- `services/experiment/draft_probe.py` (draft search probing, local boolean combine evaluation up to `READ_CAP`, and materialization fallback)
- `services/experiment/reading_count.py` (reading count estimation and local id arithmetic)
- `ai/single/row_counts.py` (follow-up row counting for boolean and transform actions)

Related WDK count issues and earlier investigations:

- [A row the local arithmetic cannot count is counted by the site](a-row-the-local-arithmetic-cannot-count-is-counted-by-the-site.md)
- [WDK answers a 500 for a boolean over stand-alone steps](wdk-answers-a-500-for-a-boolean-over-stand-alone-steps.md)

## Upstream status

The WDK team is planning stateless `AnswerService` endpoints that accept combine and step-tree specifications directly without persisting steps or strategies. That upstream work is still in progress and no production-ready combine endpoint has shipped yet.

## What should happen when upstream ships

Once VEuPathDB ships the stateless combine `AnswerService` endpoints:

1. Migrate `services/experiment/draft_probe.py` to evaluate draft combines directly against the stateless combine endpoint, removing the `READ_CAP` local set-arithmetic path and temporary step materialization fallback for combines.
2. Migrate `services/experiment/reading_count.py` and `ai/single/row_counts.py` onto the same stateless combine endpoint so large (>50k) steps, boolean combines, and transforms all count on the site with zero writes.
3. Keep post-commit count reconciliation against the materialized WDK strategy so any upstream drift stays surfaced.
