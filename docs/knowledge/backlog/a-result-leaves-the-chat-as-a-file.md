---
type: Backlog
title: A result leaves the chat as a file
description: An agent asked for a step's genes lists hundreds of ids in the reply, because the only export tool reads a saved gene set and only the Build agent has it; give both agents one export of a step or a gene set through the site's own report, and replace the gene table under a reply with one line of count, download and site link.
tags: [export, ux, timeline, single-agent, explore]
generated: { by: claude-code/opus-5, at: 2026-12-05T05:00:00Z }
status: proposed
---

# A result leaves the chat as a file

## What happens

- `export_gene_set` (`ai/tools/standalone/export.py`) writes a CSV or TXT of a Strategist gene set. It cannot export a strategy step, and only the Build agent's toolset holds it.
- Asked for the genes of a result, the agent writes the ids into the reply. That can be hundreds of lines.
- Under a reply, the gene preview draws a small table of the first genes. It pushes the follow-up rows down and repeats what the site's own table shows.

## What should happen

1. One export tool for both agents. It takes a step or a gene set, a format (CSV, TSV or Excel) and the columns the researcher asks for. A step is exported through the site's own tabular report, so the file matches the site's download. The file shows in the timeline as a download where the tool ran. `export_gene_set` is deleted.
2. The gene preview under a reply is replaced by one line: the count, a download and a link that opens the result on the site. It shows no gene ids.
3. The shared reader section of the instructions says that a long list belongs in a file, not in the reply.

## Order

This comes after the turn timeline reaches dev (owner, 2026-12-05).
