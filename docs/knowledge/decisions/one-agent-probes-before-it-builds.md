---
type: Decision
title: One agent probes drafts through AnswerService before committing a strategy
description: Retire the Explore/Build split and Decisions router into a single graph (`route -> apply_row | single -> finalize_turn`), introduce a step-by-step AnswerService draft-probing workflow with deterministic sanity flags and post-commit count reconciliation, consolidate redundant tools on `single`, and replace `ReviewPanel` and `ModeSwitch`/`ExploreMark` with a Strategy-default right rail displaying live `data-draft-snapshot` state.
tags: [agents, single-agent, answer-service, draft, ui, graph]
generated: { by: antigravity, at: 2026-12-10T00:00:00Z }
status: stable
---

# What was decided

## 1. One agent, no Explore/Build split

Strategist retires the separate Explore agent and the `gpt-6-luna` Decisions turn router. Every conversation runs in one graph:

`route -> apply_row | single -> finalize_turn` (`ai/graph/builder.py`).

Exploratory questions, count lookups, parameter probes, and strategy builds all run through `single` in one continuous reasoning trace instead of detouring through a separate read-only agent or forcing a hand-off via a build row.

**Persisted compatibility.** Existing conversation rows, checkpoints, and API clients remain readable:

- Historical `conversation_modes` rows and archived checkpoints with `explore`-phase parked calls or legacy mode fields are tolerated on read and routed cleanly to `single`.
- Retired wire part kinds and mode badges degrade without error in stored event logs.

## 2. Step-by-step draft probing before commit

Instead of mutating WDK on the first build attempt, `single` probes candidate steps and combines as in-memory drafts before committing:

`probe_search -> combine_drafts -> inspect_draft -> commit_strategy`.

- **Stateless probing.** Single searches are queried through stateless WDK `AnswerService` endpoints (`/reports/standard` and `/columns/*/reports/byValue`) without writing steps or strategies to the site.
- **Draft combines.** Boolean draft combines are evaluated locally in Python up to `READ_CAP` (50,000 records), falling back to temporary WDK materialization for steps over 50,000 records and for transforms. Once WDK ships stateless combine endpoints, draft combines move onto those endpoints ([move draft combines onto WDK stateless combine answer endpoints](../backlog/wdk-stateless-combine-answer-endpoint.md)).
- **Deterministic sanity flags.** Draft probing and inspection emit typed diagnostic flags on the draft state rather than relying on model prose alone:
  - `empty_result` - a search or combine returns zero records
  - `no_op_filter` - a combine or filter leaves the input count unchanged
  - `disjoint_organisms` - combined inputs share no common organisms
  - `multi_organism_spread` - a step spans multiple organisms unexpectedly
  - `near_whole_genome` - a search returns nearly every gene of the target organism
  - `read_cap_exceeded` - a step exceeds `READ_CAP` (50,000) and requires materialization or site-side counting
  - `count_drift` - a probed draft count differs from the materialized WDK step count
- **Post-commit reconciliation.** `commit_strategy` materializes the checked draft on WDK and reconciles every step count against the live WDK strategy response, surfacing `count_drift` if the site disagrees with the draft probe.

## 3. Tool consolidation on `single`

Redundant Explore-only wrappers, `propose_readings`, and duplicated read/plan surfaces are consolidated onto `single`. One toolset owns search discovery, parameter validation, draft probing (`probe_search`, `combine_drafts`, `inspect_draft`), strategy commitment (`commit_strategy`), and incremental edits.

## 4. Strategy-default right rail and live draft visualization

- `ReviewPanel`, `ModeSwitch`, and `ExploreMark` are retired from the web client.
- The right rail defaults to the `Strategy` view rather than a separate mode-gated review pane.
- While the assistant probes and combines drafts before commit, the server streams `data-draft-snapshot` parts so the Strategy rail renders the live candidate tree, intermediate counts, and sanity flags before `commit_strategy` writes to WDK.
- Notes, memory, and active-task sections are relocated into the right rail alongside the Strategy view so researchers see conversation state in one place.

# Why

Running a separate Explore agent behind a `gpt-6-luna` Decisions router added per-turn routing latency, split the toolset in two, misrouted roughly one in nine build requests into a read-only detour, and blocked an exploratory turn from inspecting counts and immediately building a verified strategy. Meanwhile, one-shot strategy writes without prior probing forced researchers to inspect empty intersections, mismatched organisms, and no-op filters only after WDK steps were already written. Probing drafts first through stateless `AnswerService` reports lets one agent inspect real counts and sanity flags, stream the draft visually, and commit once.

# Rejected

- **Blind one-shot `build_strategy`.** Mutating WDK before checking search counts, organism overlap, and combine selectivity leaves broken steps in the researcher's strategy and costs extra cleanup writes when a filter is empty or a no-op.
- **Keeping two agents behind a router.** Maintaining Explore alongside `single` duplicates instructions, tool wrappers, and UI mode controls (`ModeSwitch`, `ExploreMark`), and inserts an artificial hand-off between exploration and building.
- **Waiting for WDK stateless combine endpoints before shipping draft probing.** Upstream stateless combine endpoints are still work in progress; probing single searches through existing `AnswerService` reports and combining up to `READ_CAP` (50,000 records) in Python ships pre-commit probing now while keeping a clean migration path in [the backlog](../backlog/wdk-stateless-combine-answer-endpoint.md).
