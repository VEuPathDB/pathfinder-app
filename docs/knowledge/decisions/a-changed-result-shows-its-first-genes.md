---
type: Decision
title: A changed result shows its first genes
description: On a single-agent turn whose strategy changed, the node reads the root's first ten records once through the turn's reads (id, product and organism) and writes one data-gene-preview part with them and the link to the site's result table; the web draws it under the follow-up rows. A turn that changed nothing, or a strategy with no root, writes none, and a read the site did not answer writes the reason and no genes. A sampled page, a read on every turn, a revision the seat keeps apart from the turn markers and a count in place of the genes were rejected.
tags: [single-agent, web, chat, wdk]
generated: { by: claude-code/opus-5.5, at: 2026-12-04T00:00:00Z }
status: stable
---

# What was decided

**When.** The site's result table is not beside the chat in the silent beta, so a turn that
changes the result shows its first genes. The turn markers are the one record of a change
(`ai/graph/turn_records.py::TurnMarkers.changed_strategy`). Every call of the single agent
outside the reads goes through `ai/tools/toolsets/_strategy_writes.py::StrategyWritesToolset`,
which compares the written strategy (`services/strategies/written.py::written_strategy`, the
revision and the WDK step ids) before and after the call and records a strategy write when it
moved; the EDA toolset carries the same wrapper, so an export is marked the same way. A clicked
row that applied is a change on the markers themselves. When a run of the `single` seat ends,
it writes a preview for each change the markers hold that no earlier run of the same message
previewed (`TurnMarkers.take_unpreviewed_change`), so a resumed run that writes nothing shows
no second preview. Explore turns and pipeline turns write no preview.

**The read.** `services/strategies/gene_preview.py::read_gene_preview` sends one standard
report on the root step through the client, so the turn's reads (`turn_reads`) hold it like
every other step report: ten records, the representative transcript of each gene
(`view_filters_for`), with the record type's product attribute
(`services/gene_records/attributes.py::product_attribute`) and `organism`. Each row names the
gene id (`extract_gene_id`), the product and the organism without markup. The link is the
result table of the root (`services/strategies/result_list.py::live_result_list_url`), the same
link the facts show. A strategy with no root on the site has no preview.

**A failed read.** When the site refuses the read or does not answer, the part carries no genes
and the site's words (`GenePreview.not_read`), and the web shows that sentence and the link in
place of the rows. A preview never shows other genes or a count in place of the ones it could
not read.

**The part.** `domain/gene_preview.py::GenePreview` (`data-gene-preview`) holds the link, at
most ten genes and the reason a read failed; a preview with a reason holds no genes. The web map
keeps the kind at `noRender`, and `content/parts/GenePreview.tsx` draws the reply's last
preview under its follow-up rows, with an "Open the full table" link.

# Why

The researcher sees what a change did to the result without opening the site, and the genes
come from the same cached report path every other read takes, so the preview adds one request
on a turn that changed the result and none on a turn that did not.

# What was rejected

**The library's sampled first page** (`veupathdb_mcp.wdk.step_sample_answer`). It reads four
times the page to keep one transcript per gene and drops the attributes it was refused without
saying so; the view filter gives one row per gene in one page of ten, and a refused attribute is
a failed read.

**A read on every turn.** A turn that changed nothing shows the same genes as the turn before.

**A revision the seat keeps apart from the turn markers.** It is a second home for "this turn
changed the strategy": the stop reply, the budget report and the facts read the markers, and
they would disagree with the preview on every single-agent write. A move the researcher made on
the site is shown on the site and is not this turn's change.

**A count when the genes were not read.** The facts already state the count; a preview that
replaces the genes with something else hides the failure.
