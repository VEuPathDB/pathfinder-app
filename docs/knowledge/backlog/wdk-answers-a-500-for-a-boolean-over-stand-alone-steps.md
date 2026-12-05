---
type: Backlog
title: WDK answers a 500 for a boolean over stand-alone steps
description: An anonymous boolean report whose inputs are all stand-alone steps fails with a bare 500 because AnswerService.loadContainer reads a null strategy; the owner reports it to VEuPathDB with the one-line fix.
tags: [wdk, upstream, counts]
generated: { by: claude-code/opus-5, at: 2026-12-05T07:00:00Z }
status: proposed
---

# WDK answers a 500 for a boolean over stand-alone steps

## What I did

On QA PlasmoDB (build 72) the test account created two stand-alone steps that belong to no strategy: signal peptide (479 genes) and transmembrane domains (524 genes). It then sent one anonymous answer report on the transcript boolean search (`boolean_question_<recordClass>`), with INTERSECT and the two step ids as inputs.

## What I got

`HTTP 500`, body `Internal Error`. When one input is a step of a strategy, the same request answers `44`, and a strategy built from the two searches also counts 44.

## Why that's wrong

`loadContainer` collects stand-alone steps in `stepsForLookup` on purpose, so the request is valid and should answer 44. A bare 500 also hides the difference between an invalid request and a server fault.

## Why it happens

In WDK `Service/src/main/java/org/gusdb/wdk/service/service/AnswerService.java` (`master` at `6d0b82ee`), `strategy` stays null when no input belongs to a strategy. Then `container.addAll(strategy.getAllSteps())` near line 386 throws a NullPointerException. Every earlier use of `strategy` in that method checks for null first.

## Fix

Guard that line: `if (strategy != null) container.addAll(strategy.getAllSteps());`

## What you'd get

The same request answers 44 and writes nothing.

## Who does it

The owner files this with VEuPathDB. Strategist sends nothing external. The measurement is in scratch-mirror `qa-row-count-check.md`.
