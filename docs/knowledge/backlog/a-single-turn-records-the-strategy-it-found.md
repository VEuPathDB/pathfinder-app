---
type: Backlog
title: A single-agent turn records the strategy it found
description: The facts state the count a step held before this turn's write only when the turn markers hold the strategy as the message found it, and only the Lead's pre-turn records it; record it on single-agent turns before a clicked row applies, so the facts show "was N".
tags: [single-agent, facts, chat]
generated: { by: claude-code/opus-5.5, at: 2026-12-04T00:00:00Z }
status: proposed
---

# A single-agent turn records the strategy it found

`TurnMarkers.count_before` and `root_count_before` (`ai/graph/turn_records.py`) read
`at_arrival`, which `record_arrival` and `record_change_at_arrival` fill. Only the Lead's
pre-turn (`ai/lead/pre_turn.py`) calls them. A single-agent turn now marks its writes on the
turn markers, but it holds no arrival, so its facts never state the count a step held before
the write.

The single graph runs `route`, then `apply_row` for a click, then the `single` seat. The
arrival is the strategy before the clicked row applies, so it is recorded before `apply_row`
writes, once per message.

Done when a single-agent turn that changes a step's count shows the count before it in the
facts part, with a graph-level test on a mock single thread for a typed message and for a
clicked row.
