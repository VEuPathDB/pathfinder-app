---
type: Decision
title: A row click carries its row id
description: A click on a follow-up row sends the row's words as a message and its id as rowId, this host's one request extension; a graph node applies the stored row by id before the agent runs, ids run on across the thread, and a row whose step moved applies nothing. Text alone, the id in a message part, the id in PROTOCOL.md and ids that restart each turn were rejected.
tags: [protocol, chat, rows, single-agent, graph]
generated: { by: claude-code/opus-5.5, at: 2026-12-04T00:00:00Z }
status: stable
---

# What was decided

**The wire.** A click sends the row's label as the user message's text and the row's id as
`rowId` on `ChatRequestBody`, a string `r` plus digits. `rowId` is the one field this host
adds to the request body. The protocol's `request_extensions` table ships empty and its prose
says a host documents its own extensions; this page is that document. The gate is
`apps/api/src/strategist/tests/unit/ai/conversation/test_request_body.py`: the body is the core
table plus `rowId`.

**The turn.** The worker puts the click on the graph input as `clicked_row` (the row id and the
user message it rode, `domain/follow_ups.py::ClickedRow`). `PipelineState.clicked_row_id` names
the row only while the turn answers that message, so a click a failed turn left in the
checkpoint is never applied by a later message. A resume carries no click.

**The node.** On a `single` thread the route node sends a click to `apply_row`
(`ai/graph/apply_row_node.py`), which reads the site into the thread, applies the open row
through the commit path the agent's write tools use (`ai/single/row_writes.py`), closes the
row and records a `RowOutcome` on the turn's markers before the agent runs. A click counts as
the researcher's agreement, so a remove runs without an approval card. A change row
(`replace_step`, `remove_step`, `change_value`) holds the revision of its target step when it
was stored (`domain/strategy/revision.py::step_revision`); when the step moved since, nothing
is applied and the outcome is `stale`. A `finish` or `other` row applies nothing and its words
reach the agent as the message. An id no longer open applies nothing and the turn runs as the
typed message. A pipeline thread reads a click as a typed message.

**The ids.** `suggest_next_steps` numbers rows on from the last id the thread issued
(`FollowUpRows.issued`), so the rows of one reply never share an id with the rows of another.

# Why

Code holds the values the row was built from, so applying the stored row by id is exact; a
model that reads the label again can misread it. The click names the row it came from, and
a tab that still shows an older reply can send an old id, so an id that restarted at `r1`
every turn would apply a newer row the researcher never saw.

# What was rejected

**Send text only.** The model reads the words again and can build a different step from them.

**Carry the id in a data part on the user message.** The turn's state is built from the
runtime's `TurnStart`, which carries text and files only, so a part would need a release of
the runtime to reach the graph; the body field reaches the worker on the job payload as it is.

**Name `rowId` in `PROTOCOL.md`.** The protocol is shared by every assistant the runtime
serves; a field only this product reads is not a rule a second host follows.

**Ids that restart each turn.** A click from an older reply would name a row of the newer one.
