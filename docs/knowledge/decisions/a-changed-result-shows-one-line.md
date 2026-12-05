---
type: Decision
title: A changed result shows one line
description: On a single-agent turn whose strategy changed, the node writes one data-result-line part with the root's count in the site's words, the site's name and the link to the site's result table, with no WDK read; once the turn ends the web draws it under the reply as "<count> genes · Download CSV · Open on <Site>", and Download CSV is a link to the export route, which makes the site's own tabular report each time it is followed. A table of the first genes, a read on every turn and a count read apart from the build were rejected.
tags: [single-agent, web, chat, wdk, export]
generated: { by: claude-code/opus-5.5, at: 2026-12-05T00:00:00Z }
status: stable
---

# What was decided

**When.** The turn markers are the one record of a change
(`ai/graph/turn_records.py::TurnMarkers.changed_strategy`). Every call of the single agent
outside the reads goes through `ai/tools/toolsets/_strategy_writes.py::StrategyWritesToolset`,
which records a strategy write when the written strategy moved; the EDA toolset carries the
same wrapper, and a clicked row that applied is a change on the markers themselves. When a run
of the `single` seat ends, it writes a line for each change the markers hold that no earlier
run of the same message showed (`TurnMarkers.take_unpreviewed_change`), so a resumed run that
writes nothing shows no second line. Explore turns write none, and a strategy with no root on
the site has none.

**The part.** `domain/result_line.py::ResultLine` (`data-result-line`) holds the size, the
site's name and the link. `ai/graph/_result_preview.py::result_line` builds it from what the
build already holds: the root's count from `domain/strategy/build_outcome.py::built_counts`,
in the site's words (`counted_records`), or none when the site did not count it; the link is
the result table of the root (`services/strategies/result_list.py::live_result_list_url`), the
same link the facts' strategy link carries. It sends no request.

**The web.** `content/parts/ResultLine.tsx` draws the reply's last line under it once the turn
stops streaming, before the follow-up rows. "Download CSV" is a link to the part's
`downloadUrl`, `GET /api/v1/exports/conversations/{id}/result?format=csv&step=<root>`, which runs the export
the agents' tool runs
([a result leaves the chat as the site's file](a-result-leaves-the-chat-as-the-sites-file.md))
on the root step the line counts and redirects to the file the site serves. A shared thread shows no
download. The line shows no gene ids. A turn that ends on a strategy change line draws no
result line: the newest change line carries its links
([a turn shows the strategy change it made](a-turn-shows-the-strategy-change-it-made.md)).

# Why

The researcher sees how large the changed result is and reaches the whole of it in one click,
either as the site's own table or as the site's own file. Ten genes repeated what the site's
table shows, pushed the rows down and cost a report request on every changed turn.

# What was rejected

**A table of the first genes under the reply.** It shows a page of ids the site's table
already shows, and it was the one place a turn read a report only to draw it.

**A read on every turn.** A turn that changed nothing shows the same result as the turn before.

**A count read apart from the build.** The build already counted the root; a second read is a
second home for the same number and could disagree with the facts.
