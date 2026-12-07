---
type: Decision
title: A turn's records sit in a summary below the reply
description: The parts that state a turn as a whole (the facts, the sources, the EDA setup) draw in one open summary below the reply, without the steps, result, last change and link unless the server marks the settled facts of a turn that changed nothing as showing them, lettered and in two columns from three sections; an exhibit a tool produced draws where its tool ran, and results, cards that ask for a click and turn notices stay in the reply.
tags: [thread, figures, layout, facts]
generated: { by: claude-code/opus-5.5, at: 2026-12-05T00:00:00Z }
status: stable
---

# What was decided

`TurnSummary` (`features/conversation/thread/TurnSummary.tsx`) draws, below an assistant
message's reply, the parts `SUMMARY_KINDS` names (`content/summaryParts.ts`), each through its
own card in a lettered section (`A. Strategy`, `B. Sources`, ...) in that fixed order. In the
reply flow those kinds draw nothing.

A turn that changed the strategy shows it on its change line
([a turn shows the strategy change it made](a-turn-shows-the-strategy-change-it-made.md)), so
its summary draws the facts without their steps, result, last change and result link. The
server decides it: `TurnFacts.shows_strategy` is true only on the settled facts
(`_lead_facts.py::show_the_facts`) of a turn whose `TurnMarkers.changed_strategy` is false, and
the facts a streamed reply previews never show the strategy, because a later write can still
change it. The web draws those four only when the flag is set, so no section appears while a
turn streams and then vanishes when its change line arrives. The part keeps all the facts, so
the reply links, the eval extract and the transcript still read the steps. A section with
nothing left to draw is dropped, and a summary with no section is not drawn. A reply that
changed nothing shows the steps, the result and the link in its facts once the turn settles;
the last change is never drawn there, because the change line of the turn that made it shows
it, and a turn that changed nothing would show an earlier turn's change as its own. The
summary draws the text the server wrote
([the server writes every line a researcher reads](the-server-writes-every-line-a-researcher-reads.md)).

| Draws where it arrived | Goes to the summary |
|---|---|
| The reply text and the work-line groups | `data-facts` (`Strategy`), less its notices |
| Cards that ask for a click (`CARD_TOOLS`), gene sets | |
| `data-control-test-results`, `data-eda.subset-preview`, `data-memory-retrieved` | `data-research.sources` |
| EDA plots, PCA, statistics, comparisons, separations | `data-eda.analysis-state` (the last) |
| Turn notices: stopped, failed, withdrawn, and the facts' refusal and stopped check | |

An exhibit a tool produced sits in the timeline right after the group that ran the tool
([a turn shows its work as lines](a-turn-shows-its-work-as-lines.md)), so a link to it
(`#table-<n>`, `#figure-<n>`) reaches it without opening anything. The summary starts folded,
since the reply and the change line carry what a reader needs first, and no numbered exhibit
sits in it; its toggle names the section count, the last facts' result and its caveats. From three
sections it reads in two columns on a wide screen, with the facts across both; on a phone it
is one column. One unlayered rule in `styles/globals.css` gives every section one body size and
one heading size, over the size classes each card carries. The facts list the records a turn
read, the genes the message names, each listing and each record's orthologs as tables of ten
rows a page (`ExhibitTable`'s `pageSize`), so a long list never runs the summary long. The
sources stay in one list because a reply cites them as a whole.

# Rejected

- **Every card in the reply flow.** The reply sat under the records it summarizes; a build
  turn drew its reply after about 4,000 px of records.
- **Every record in the summary, exhibits included.** A table or a figure a tool produced lost
  its place next to the step that made it, and the timeline read as steps with no results.
- **Hiding the facts entirely.** The reply restates no fact, so the result count stays on the
  toggle and the refusal stays in the reply.
- **The strategy beside its change line.** The summary repeated the steps, the result, the
  last change and the result link the change line shows, and the strategy's name twice.
- **The web drops the strategy beside a change part.** The change part is written at the end of
  the turn, so the facts drew the strategy while the reply streamed and lost it when the change
  line arrived.
- **Facts without the strategy fields on a changing turn.** The eval extract, the transcript and
  the reply links read the steps from the same part.
- **No strategy in the facts at all.** A reply that only read the strategy has no change line,
  so its facts are the one place it shows the steps and the result.
- **A per-card collapse.** It keeps each card's own type and spacing, and the records still
  stand between the tool calls and the reply.
