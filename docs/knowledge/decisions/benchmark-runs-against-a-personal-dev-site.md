---
type: Decision
title: Benchmarks run against a personal dev site with build-keyed gold gene sets
description: Strategist benchmarks target a researcher's personal dev site with WDK query caching enabled, grade strategy equivalence via build-keyed gold gene-set Jaccard overlap, clean up temporary WDK strategies per case, and store private judge and heldout splits outside the app repo. Running benchmarks against shared QA sites and building an offline WDK simulator were rejected.
tags: [evals, benchmark, testing, wdk]
generated: { by: antigravity, at: 2026-12-09T00:00:00Z }
verified: { by: antigravity, at: 2026-12-09T00:00:00Z }
status: stable
---

# Benchmark runs against a personal dev site

## Context

Benchmarking AI strategy synthesis across multiple runs and seeds exercises real WDK searches, transforms, combines, and strategy trees. Evaluating equivalence requires checking whether the produced strategy retrieves the same gene set rather than matching a single syntactic tree or stale recorded count.

## Decision

Strategist benchmarks run against an isolated personal dev site (`muharram.yml` stored outside `deploy/sites/` in the private benchmark repository) with WDK query caching enabled, and grade outcomes semantically using build-keyed gold gene-set Jaccard overlap:

- `muharram.yml` (passed via `--sites`) points to `muharram.{veupathdb,plasmodb,orthomcl}.org` while leaving `deploy/sites/qa.yml` as the only site config inside `pathfinder` (so CI and standard dev runs stay on shared QA).
- `evals` defines explicit gold trees (`GoldReading`, `GoldStepSpec`) materialized via `evals derive-golds` into a local build-keyed `GoldCache` (`<siteId>/<build>/<case>.json`). Cases with cached golds grade full root gene ID overlap (`jaccard`, `precision`, `recall`, `f1`) alongside deterministic reply checks (`acknowledges_empty_result`, root-count match, exact answer count match).
- `evals run` supports `--corpus`, `--gold-cache`, `--seeds`, `--concurrency`, `--sweep-wdk` (deleting temporary WDK strategies opened by each case in a `finally` block), `--baseline` (`do-nothing`, `single-search`, `no-tools`), and `--aggregate-only`.
- `evals compare` performs paired cluster-bootstrap CIs and two-sided exact sign tests across multi-seed runs against a pre-committed `DecisionRule`.
- Private `judge` and `heldout` corpus splits live in the separate private repository `VEuPathDB/ai-strategy-benchmark` (data-only, no workflows) so case prompts and gold trees never enter the public application repository.

## Rejected alternatives

- **Shared QA sites under multi-seed load.** Multi-seed and concurrent sweeps can stress shared QA Tomcat/userdb pools and pollute shared accounts. Isolating load on a personal dev site with higher pool sizes, WDK caching, and per-case strategy cleanup eliminates impact on other developers.
- **Full offline WDK REST simulator and gene-index database.** Re-indexing VEuPathDB organism/search metadata into SQLite/roaring-bitmap tables duplicates WDK parameter validation, oracle query execution, and cross-step transform semantics, introducing simulator drift whenever WDK models or builds change. Running against real WDK with WDK query caching preserves true search and parameter semantics directly.
