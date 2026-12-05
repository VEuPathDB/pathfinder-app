---
type: Backlog
title: A row the local arithmetic cannot count is counted by the site
description: Follow-up rows are counted locally from a search's ids and the current step's ids, so a transform row, a changed-value or replaced-step row, and any row on a step over the id cap show no count; an anonymous report on WDK's boolean or transform search, with its inputs set to the thread's existing steps, counts them on the site with no write.
tags: [rows, wdk, counts, single-agent]
generated: { by: claude-code/opus-5, at: 2026-12-05T06:00:00Z }
status: proposed
---

# A row the local arithmetic cannot count is counted by the site

## What happens

`ai/single/row_counts.py` measures only an `add_step` row whose operator is INTERSECT, UNION or MINUS, and only when the current step lists at most `STEP_IDS_CAP` ids. It runs the row's search as an anonymous report and does the set arithmetic locally (`domain/follow_ups.py::joined_count`). A transform row, a row that changes a value or replaces a step, and any row on a larger step show no count.

## What WDK offers

An anonymous answer report on `boolean_question_<recordClass>` or on a transform search can name steps of a strategy that the caller owns as its inputs. WDK resolves them through `AnswerService.loadContainer` and writes no step or strategy. Source: WDK `master` at `6d0b82ee`, `AnswerService.java:320-390` and `StepContainer.java`. The full reading is in the 2026-12-05 investigation (scratch-mirror `wdk-stateless-tree.md`).

Limits:
- New structure can go only one level above existing steps.
- A report whose inputs all lie outside any strategy fails with a 500, because `strategy` is null at `AnswerService.java:386`. This bug should be reported to VEuPathDB through the owner.
- The path is undocumented.

## Measured on QA (2026-12-05, PlasmoDB build 72)

- Signal peptide INTERSECT TM (479 and 524 genes). Local: 44, in 0.99 s, 304 KB, 1,003 ids held. Site boolean count: 44, in 0.74 s plus a throwaway step delete, 286 bytes. A built strategy: 44.
- Orthologs in P. vivax P01. Local: no count. Site transform count: 472, in 0.31 s, 274 bytes, 1 request, nothing written. A built strategy: 472.
- At the 5,000-id step cap, local counting reads about 3 MB in 7 requests. The site count stays one request of about 270 bytes and works past the cap.
- A boolean whose inputs are all stand-alone steps returns a 500 from WDK.
- Report: scratch-mirror `qa-row-count-check.md`.

## What should happen

1. Keep local arithmetic for an `add_step` row on a step under the cap. It costs about the same and needs no throwaway step.
2. Count a transform row with the site's anonymous transform report, its input set to the thread's step. No write.
3. Count a row on a step over the cap with the site's boolean report. It needs one stand-alone step for the new search, deleted afterward.
4. Any failure shows no count, never a guessed one.
5. Record the WDK facts in the client library's WDK knowledge bundle.

## Order

This comes after the head-to-head bug-fix round, and starts only when the owner says so (owner, 2026-12-05). The owner reports the WDK 500 to VEuPathDB.
