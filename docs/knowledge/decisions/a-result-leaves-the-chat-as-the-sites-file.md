---
type: Decision
title: A result leaves the chat as the site's file
description: Both agents hold one tool, export_result, that makes a CSV or TSV of a strategy step or of a saved gene set through the site's own attributesTabular report; columns are the record type's report attributes, refused by name when unknown; the file shows under the reply as a link to a Strategist route that makes a fresh temporary result each time it is followed. Excel, a step file Strategist writes itself, a standard-report download, a stored site link and an ids-only gene set file were rejected.
tags: [export, wdk, single-agent, explore, web]
generated: { by: claude-code/opus-5.5, at: 2026-12-05T00:00:00Z }
status: stable
---

# What was decided

**One tool, one service function.** `ai/tools/standalone/export.py::export_result` is in the
single agent's and the Explore agent's toolsets. It checks the ask with
`services/export/step_report.py::plan_step_report` (the columns and the count, no file) and
returns a link, never a site URL (`services/export/links.py`). Two routes make the file each time
the link is followed and answer with a redirect to it:
`GET /api/v1/exports/conversations/{id}/result?format&step&columns` (a step the thread's strategy
holds, else its result step, through `ConversationService.export_the_result`) and
`GET /api/v1/gene-sets/{id}/file?format&columns` (an owned gene set). Both call
`export_step_report`. Nothing else exports a step.

**Only when asked.** The tool's description says it runs only when the researcher asks for a
file, and neither agent's instructions send a long list to a file: a long list stays out of the
reply, and the line under a changed strategy already offers Download CSV. A file nobody asked
for goes stale at the next change and can be downloaded by mistake.

**The site's report.** `export_step_report` makes the file through `veupathdb-py`
`TemporaryResultsAPI.get_download_url`, a temporary result with the WDK reporter
`attributesTabular` and `{attributes, includeHeader: true, attachmentType}`: `csv` for CSV, `text` for TSV
(tab-delimited, served as `.txt`). A transcript step's file has one row per gene: the step's
view filter (`veupathdb_mcp.wdk.view_filters_for`) goes to `get_download_url`, which sends it as the
reporter's `applyFilter: true`, so the rows match the gene count the line shows. The file is the
one the site's own download gives with "Include only one transcript per gene", and the
browser fetches it from the site's `/temporary-results/{id}`, which needs no login and expires
after an hour (WDK `TemporaryResultService`, `TemporaryResultFactory.EXPIRATION_MILLIS`). A
message stores the Strategist link, so a download in an old thread still works.

**Columns.** The record id attribute comes first. Asked columns must be attributes of the
record type, or dynamic attributes of the step's search, that the report offers
(`isInReport`); any other name is refused before the request with the names that exist
(`veupathdb_mcp.records.UnknownNameError`), because WDK accepts an unknown attribute when the
temporary result is made and refuses it only when the file is read. With no columns asked, the
file has the step's chosen columns, else the search's default attributes; with none, WDK
writes an empty file.

**A gene set.** `step_report.py::gene_set_step` takes the step that holds exactly the set's genes
(`veupathdb_mcp.wdk.frozen_step_id`: an id-list dataset, a gene-id search and an internal
strategy, kept per account and membership), and the same report runs on it, with columns.
Explore names a gene set only with the researcher's leave
(`explore-reads-the-account-with-leave.md`).

**The timeline.** The tool records its file on the turn's markers (`TurnMarkers.record_file`),
and the turn shows it under the reply as a `FileChunk`, which the web draws as a download link
(`content/parts/FileDownload.tsx`). A file the turn's result line already offers is not shown
twice: the result line's link names its root step, an export asked in the columns the site shows
by default links without them, and `domain/result_line.py::files_beside` drops a file whose link
equals the result line's (`ai/graph/_result_preview.py::show_a_changed_result`). An export in
other columns or in TSV keeps its own link.

# Why

An answer of hundreds of ids is unreadable and unchecked; a file from the site's own report has
the site's columns and values and matches what the researcher downloads on the site.

# What was rejected

**Excel.** WDK's `excel` attachment is an HTML table served as `application/vnd.ms-excel`
under a `.xls` name and cut off at 10 MB, and the site's own download form leaves it out
(`wdk-client` `reporterUtils.tsx`). It is not a workbook, so it is not offered.

**A step file Strategist writes itself.** Paging the standard report into a CSV is a second
copy of the site's tabular writer that can drift from it.

**The standard report as a download.** The library's download sent the standard report for
every format, so a CSV held JSON; the agent tool over it is deleted and the library serves the
format asked from 0.9.0b32.

**A stored site link.** A temporary result expires after an hour, so a message that holds one
goes dead in an old thread.

**An ids-only gene set file.** It had no columns and was a second file writer beside the site's
report; the gene set's own step gives the site's file.
