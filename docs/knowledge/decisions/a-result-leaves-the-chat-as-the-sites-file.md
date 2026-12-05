---
type: Decision
title: A result leaves the chat as the site's file
description: Both agents hold one tool, export_result, that makes a CSV or TSV of a strategy step through the site's own attributesTabular report as a temporary result the site serves, or of a saved gene set's ids; columns are the record type's report attributes, refused by name when unknown; the file shows where the tool ran as a download. Excel, a step file Strategist writes itself, a standard-report download and columns on a gene set were rejected.
tags: [export, wdk, single-agent, explore, web]
generated: { by: claude-code/opus-5.5, at: 2026-12-05T00:00:00Z }
status: stable
---

# What was decided

**One tool, one service function.** `ai/tools/standalone/export.py::export_result` is in the
single agent's and the Explore agent's toolsets. With a step (or neither argument, for the
strategy's result step) it calls `services/export/step_report.py::export_step_report`; with a
gene set it calls `ExportService.export_gene_set`. The thread's result route
(`POST /api/v1/exports/conversations/{id}/result`) calls `export_step_report` on the root step
through `ConversationService.export_the_result`. Nothing else exports a step.

**The site's report.** `export_step_report` posts a temporary result
(`veupathdb-py` `ResultsAPI.create_temporary_result`) with the WDK reporter `attributesTabular`
and `{attributes, includeHeader: true, attachmentType}`: `csv` for CSV, `text` for TSV
(tab-delimited, served as `.txt`). The file is the one the site's own download gives, and the
browser fetches it from the site's `/temporary-results/{id}`, which needs no login and expires
after an hour (WDK `TemporaryResultService`, `TemporaryResultFactory.EXPIRATION_MILLIS`).

**Columns.** The record id attribute comes first. Asked columns must be attributes of the
record type, or dynamic attributes of the step's search, that the report offers
(`isInReport`); any other name is refused before the request with the names that exist
(`veupathdb_mcp.records.UnknownNameError`), because WDK accepts an unknown attribute when the
temporary result is made and refuses it only when the file is read. With no columns asked, the
file has the step's chosen columns, else the search's default attributes; with none, WDK
writes an empty file.

**A gene set.** Its file holds the gene ids alone, written by Strategist and stored briefly in
Postgres. Columns on a gene set are refused, because the library has no report on a search
configuration that is not a step.

**The timeline.** The tool returns a `FileChunk`, and the web draws a file part of an assistant
message as a download link where the tool ran (`content/parts/FileDownload.tsx`).

# Why

An answer of hundreds of ids is unreadable and unchecked; a file from the site's own report has
the site's columns and values and matches what the researcher downloads on the site.

# What was rejected

**Excel.** WDK's `excel` attachment is an HTML table served as `application/vnd.ms-excel`
under a `.xls` name and cut off at 10 MB, and the site's own download form leaves it out
(`wdk-client` `reporterUtils.tsx`). It is not a workbook, so it is not offered.

**A step file Strategist writes itself.** Paging the standard report into a CSV is a second
copy of the site's tabular writer that can drift from it.

**The standard report as a download.** The JSON reporter (`get_download_url` and its tool) gave
JSON under a CSV name; the tool is deleted.

**Columns on a gene set.** They need a report on a search configuration with no step, which the
library does not offer.
