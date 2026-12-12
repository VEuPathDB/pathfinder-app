---
type: Decision
title: A row click carries its row id
description: A click on a follow-up row sends the row's words as a message and its id as rowId, this host's one request extension; a graph node applies the stored row by id before the agent runs, ids run on across the thread, a row whose step moved or whose site did not answer applies nothing, a change row shows words code builds from its action and values in the site's display words under the model's label, and code measures a row's count. Text alone, the id in a message part, the id in PROTOCOL.md, ids that restart each turn and a count the model states were rejected.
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
through the stated-operation reader and the commit path the agent's write tools use
(`ai/single/row_writes.py`), closes the row, records a `RowOutcome` on the turn's markers and,
when the row applied, writes a `data-graph-snapshot` part, all before the agent runs. When the
site did not answer the read, nothing is applied and the outcome is `site_not_read`. A click
counts as the researcher's agreement, so a remove runs without an approval card. A change row
(`replace_step`, `remove_step`, `change_value`) holds the revision of its target step when it
was stored (`domain/strategy/revision.py::step_revision`); when the step moved since, nothing
is applied and the outcome is `stale`. The `finish` row applies nothing and its words reach the
agent as the message. Every other row the single agent offers is a change this thread applies
(`add_step`, `replace_step`, `remove_step`, `change_value`) or a question (`ask`), which applies
nothing and goes to Explore as the message. A row is never a file or another site: the result's
file and site page are on the line under a changed result, and a route to another site is the
reply's vouched link. A stored row of a
retired kind is dropped when the rows are read (`OnErrorOmit`), and the web draws the stored
part's other rows (`DataFollowUps.tsx::lastFollowUps`). An id no longer open applies nothing and
the turn runs as the typed message. A pipeline thread reads a click as a typed message. A click while a card is
parked answers that card as typed words and applies no row; the row stays open.

**The label.** A click applies with no card, so the words the researcher clicks must say what
the row does. The operator's words open an add row ("Keep those", "Add", "Remove those").
For a change row, `suggest_next_steps` reads the row's values by the site's rules and builds
the opening in code (`domain/follow_ups.py::change_words`), in the words the site shows: the
target step's name, the new search's display name (`search_display_name`), and each value as
`bind_values` reads it on the search's sheet (`value_words`): the parameter's display name and
the value's vocabulary label, or a filter's clauses under their field names. A pick is worded
by the terms the row states when the sheet labels each of them, so a species names itself and
not every strain the site expands it to (`ai/single/rows.py::_shown`). The sheet's
dependent vocabularies are read under the values the step will hold, so a dependent term shows
its label. A stated value the reader gives back nothing for refuses the row. A remove opens
"Drop <step>", a replace "Replace <step> with <search> (<parameter>: <value>, ...)" and a
value change "Set <parameter> to <value>, ... on <step>". The row stores these words as
`action_words`, and the web draws them under the row's label (`DataFollowUps.tsx`), once
when the label already is those words, so the
researcher reads the exact search and values a click writes beside the model's words for
what it means; the label of a change row is the model's own. An add row's label still opens
with its operator's words. Every row's
values are read by the site's rules when it is stored, measured or not, so a stored row holds
values the site accepts. The step an add or replace row writes is named by the commit, as
every new step is (see below), never by the model. A change_value row may state `step_name`,
the name the model gives the step when its old name would no longer describe the values the
change writes; the click applies it beside the values as `UpdateStepMetaOp`, the operation
`update_step_metadata` writes on the edit path, so the step keeps one name on the site and
here. A name Strategist generated follows its values without it
([a generated name follows the steps it names](a-generated-name-follows-the-steps-it-names.md)). `<step>` is the target step's name
(`display_label`), the name the strategy panel shows.

**The count.** The model states no count. For an add row joined onto a built root, code reads
the root's gene ids once per call and which of them each row's search holds (`ai/single/row_counts.py`,
through the evidence facade) and stores the joined count: INTERSECT is the held ids, MINUS the
root less them, UNION the root plus the search less them. A row shows no count when its
search is an expensive one (`runs_an_expensive_search`) or one this process measured as slow
(`counts_slowly`), when either read was partial, and for every other kind.

**The web.** The rows of a reply's last `data-follow-ups` part are drawn under the reply text,
wherever the part arrived in the message (`content/parts/DataFollowUps.tsx`); the inline map
keeps the kind at `noRender`. A row shows its count only when code measured one. A click sends
the label as the text and `runtime/buildRequestBody.ts::clickedRowRequest` as the request
options, so `rowId` reaches the body through the one builder. The rows of a reply that is not
the thread's last, and every row while a turn runs, a card waits for an answer or the thread
is a shared view, take no click.

**The ids.** `suggest_next_steps` is optional for typed strategy edits, and
`single/follow_up_generator.py::maybe_offer_post_reply_follow_ups` generates 1-2
researcher-voiced `ask` rows after the delivered reply finishes when the main agent omits
questions (`FollowUpRows.appending_questions` when edit rows were already offered). Both paths
share monotonic `FollowUpRows.issued` ids and emit the same `data-follow-ups` stream part so
rows of one reply never share an id with another.

# Why

Code holds the values the row was built from, so applying the stored row by id is exact; a
model that reads the label again can misread it. The click names the row it came from, and
a tab that still shows an older reply can send an old id, so an id that restarted at `r1`
every turn would apply a newer row the researcher never saw.

# What was rejected

**An `other` row, words the researcher would send as a message.** With it, the model offered
almost only messages: on the signal-peptide request plus one click it gave 4 `other` rows of
5, no add row and no count, and stating the facts of each kind in the tool description did
not change that (2 `other` of 2). The kind also let a row tell the researcher to go to
another site, which a click cannot do. Without it the model offers the changes code counts.

**A change label that must open with the action words.** The rule refused a clear label
("Require high expression in both male and female gametocytes") and forced a 140-character
one with a raw parameter prompt in it ("Set Samples to male gametocyte, female gametocyte,
Matches Any or All Selected Samples? to all in ..."). The action words drawn under the label
keep the exact change in sight without making the model write it.

**Send text only.** The model reads the words again and can build a different step from them.

**Carry the id in a data part on the user message.** The turn's state is built from the
runtime's `TurnStart`, which carries text and files only, so a part would need a release of
the runtime to reach the graph; the body field reaches the worker on the job payload as it is.

**Name `rowId` in `PROTOCOL.md`.** The protocol is shared by every assistant the runtime
serves; a field only this product reads is not a rule a second host follows.

**Ids that restart each turn.** A click from an older reply would name a row of the newer one.

**A count the model states.** No tool returns the count of a search joined onto the live root,
so the number the model can cite is the search's own count, shown as if it were the result.
