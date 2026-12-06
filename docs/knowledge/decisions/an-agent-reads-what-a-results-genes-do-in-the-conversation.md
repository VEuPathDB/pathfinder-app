---
type: Decision
title: An agent reads what a result's genes do in the conversation
description: Both agents answer "what do these genes do" about the thread's result from the site, with two tools. run_enrichment runs the site's own GO, pathway and word enrichment on the strategy's step as a durable task and returns each analysis's best ten terms with their statistics. read_result_table reads the first 300 rows of the result's table, product names by default, in one report request. The hand-editing screens stay removed. A CSV in place of an answer, the old workbench panel, enrichment by value and an inline enrichment read were rejected.
tags: [enrichment, wdk, single-agent, explore, durable, read-only]
generated: { by: claude-code/opus-5.5, at: 2026-12-06T00:00:00Z }
status: stable
---

# What was decided

**Two reads, both agents.** The single agent's and the Explore agent's toolsets each hold
`run_enrichment` and `read_result_table`. Each names a built step of the thread's strategy, or
none for its result step; a thread with no built result, or a step the strategy does not hold,
is sent back before anything reaches the site
(`ai/tools/standalone/_result_step.py::held_result_step`, which `export_result` uses too). The
instructions of each agent say that what a result's genes do is answered from these two reads,
not with a file.

**Enrichment is the site's analysis on the step.** `run_enrichment` runs
`veupathdb_mcp.wdk.enrichment.EnrichmentService.run_batch(step_id=...)` on the strategy's own
step (`services/enrichment.py::enrich_step`): the GO, pathway and word plugins the site runs from
the Analyze results tab, with the form's own defaults. Nothing is built by value and no
temporary dataset is made. WDK keeps each analysis instance on the step, as one the researcher
runs there; no step changes. The library reads a finished analysis on the step again when its
type and parameter values equal the ones the call would send, so asking twice adds no second tab
to the step's page (`veupathdb-mcp: docs/knowledge/decisions/an-enrichment-on-a-held-step-is-read-again-by-its-values.md`).
A result of several organisms is refused with every organism named
([the refusal](an-enrichment-over-several-organisms-is-refused.md)), and the work line says
"Refused" and why. An analysis the site answered with a 5xx or did not finish says "Failed"
and why: the library marks a refusal by the site's answer under 500. `organism` names the background only when the researcher names it, and then
`genesAnalyzed` counts that organism's genes of the step, the genes the site's plugin tests. The answer is a typed `StepEnrichment`: per
analysis, the genes analyzed, `termsFound` (every term under the form's p-value cutoff) and the
ten best terms by p-value, each with the gene and background counts, fold enrichment, odds
ratio, p-value, Benjamini and Bonferroni values, and at most twenty of its genes. The wire names
are the library's (`goId`/`goTerm`, `pathwayId`/`pathwayName`, `word`/`pathwayName`, WDK-ANS-007).
When the task's answer arrives, the genes its terms name are listed as genes of the step
(`ai/graph/_lead_durable.py::enrichments_answered`), so the reply can link them. The work line
names the step it ran on: the result, or a leaf by its name.

**Enrichment is durable.** It is the sixth durable tool: `ENRICHMENT` in
`ai/tools/standalone/enrichment.py`, `jobs/impls/enrichment_impl.py` on the worker, an estimate of
180 s. The measured times are far beyond a read's budget (20 s per request, 60 s for a listing):
all five analyses on a two-gene plasmodb set answered in 163 s, and the served by-value tool took
508.9 s at its 200-gene cap (both in `log.md`). One analysis may poll for up to 300 s
(`veupathdb.wdk.strategy_api.analyses.AnalysisPollConfig.max_wait`). A turn that waited would hold the
worker's run for minutes.

**The table is one report.** `read_result_table` calls
`services/export/step_report.py::read_step_rows`, which plans the columns with the export's
`plan_step_report` (the columns the site shows for the step by default, else the asked ones,
refused by name when the report does not offer them) and sends one standard report of the first
`RESULT_ROWS_CAP` (300) records under the step's view filter, so a transcript result reads one
row per gene. The answer states `total` and whether it is `complete`. Each row's text is
`report_row`, the one the sample read uses, keyed by `id` for the record and by each asked
column; a cell over `CELL_CHARS` (200) characters is cut and says where, so 300 rows of a long
text column stay bounded.

# What was rejected

**Offering a CSV in place of an answer.** The question is the researcher's, and a file moves the
reading back to them. A file is still made when asked ([a result leaves the chat as the site's
file](a-result-leaves-the-chat-as-the-sites-file.md)).

**Restoring the workbench panel.** The line in [Strategist shows what the AI did, and the site
edits](strategist-shows-what-the-ai-did-and-the-site-edits.md) holds: a screen the site has is a
link to it. These are reads the agent makes to answer, and they stay in the conversation, as the
decision's own read-only line allows.

**Enrichment by value.** A temporary dataset and search would analyze a copy of the result, and
the site would show the researcher no analysis on their own step.

**An inline read.** The measured times above exceed every read budget.

# What would prove this wrong

`tests/unit/services/test_an_enrichment_runs_the_sites_analyses.py` replays plasmodb's recorded
GO and pathway enrichment of one step and requires the site's terms, counts and adjusted
p-values, the refusal of a two-organism result and a named background.
`tests/unit/services/export/test_a_result_table_reads_one_report.py` requires one report with
the site's columns and view filter. `tests/unit/ai/tools/test_a_result_is_read_in_the_conversation.py`
requires both tools to run on the result step, to send back a thread with no result, and to drop
the call's reason before the tool runs.
