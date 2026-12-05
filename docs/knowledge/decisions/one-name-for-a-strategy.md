---
type: Decision
title: A strategy has one name, and the thread holds it
description: The conversation's name is the strategy's name, and an empty name is the one sign of an unnamed thread. Every push reads the thread's name under the strategy lock and sends it, or the request's name for an unnamed thread; the stored AST and the graph take the same value. The turn end writes WDK only when it writes a title. A combine no researcher named carries its operator's label. Keeping the AST name authoritative was rejected because it froze the placeholder the first build wrote.
tags: [strategy-graph, naming, wdk, gene-sets]
generated: { by: claude-code/opus-5, at: 2026-09-23T00:00:00Z }
verified: { by: claude-code/opus-5, at: 2026-12-01T00:00:00Z }
status: stable
---

# What was decided

**The thread's name is the strategy's name.** `build_strategy_session` names the
graph from the conversation first and falls back to the stored AST name only for
a thread that has none. The AST carries a copy, WDK holds a copy, and the gene
set auto-import made for the thread carries a copy until someone names the set.

**An empty name is the one sign of an unnamed thread.** The runtime's
`ConversationRepository.create` stores an empty name when its caller names none, as
`/begin` does, so `/open` with no ids makes a thread the first turn titles. The
runtime's revision `2026_12_01_0007` clears every stored `New Conversation` and
`New Conversation (<n>)`, so a thread made before the rule takes its first title too. No stored
placeholder stands for a name: "New Conversation" is the web's display fallback
(`DEFAULT_STREAM_NAME`) and never reaches the store or WDK. A branch, a copy and a
duplicate derive their name from the source's only when the source has one
(`naming.name_after`); a copy of an unnamed thread is unnamed.

**Every push reads the thread's name.** `naming.name_the_push` reads the conversation's
name under the strategy lock (`strategy_write_scope`) and sends `name_wdk_carries`: the
thread's name, else the request the thread answers cut by `provisional_strategy_name`,
else the root step's label. The commit, the spec build and the recovery re-sync all
send it in the create, the tree put and `put_the_strategy_labels`, and the graph takes
it, so the stored AST carries the same value and `graph.name` is no copy of its own. A
rename from the sidebar during a turn reaches the turn's next push. A batch that
renames the graph (`UpdateStrategyMetaOp`) sends the graph's new name, and the thread
takes it after the push. A context with no stored thread sends the graph's name.

**One module renames.** `services/strategies/naming.py::name_the_thread` writes
the conversation (the store may add a suffix to keep it unique, and every copy
takes the stored name), the AST and the auto-imported set, and
`put_the_name_on_wdk` then sends the stored name to WDK.
`rename_strategy_everywhere` does both for a sidebar rename
(`ConversationService.update`) and the agent's `rename_strategy`
(`ai/tools/standalone/strategy_rename.py`, the one rename tool an agent holds); the first
title (`name_conversation_if_unnamed`, from the turn and from `/begin`) does the
same through `name_if_unnamed`, which writes only on a thread whose name is empty. A graph edit that renames (`UpdateStrategyMetaOp`) writes the thread
through `name_the_thread_as_the_graph`, and its push sends the name to WDK.
Every write states whether the name is generated, and the turn end generates a
generated name anew when an edit moves the seed it was written over
([a-generated-name-follows-the-steps-it-names](a-generated-name-follows-the-steps-it-names.md)).

**WDK is written after the lock.** The thread's strategy lock covers the
local writes only; the WDK rename runs after it is released, bounded at 10 s,
and never raises, so a slow site cannot hold the lock or a turn's `finish`.

**WDK is reconciled, not trusted.** A refused WDK rename is logged. The read
before every push records the name WDK holds on `WDKSyncState.wdk_strategy_name`,
and a push whose tree did not move sends the name alone when WDK lags. The turn end
writes WDK only when it writes a title or a name its edits outdated; a stored AST
that carries another name takes the thread's at the next push. `put_the_name_on_wdk`
is the one WDK name write outside a push. An import from WDK names only a thread that
has no name, and a branch pushes its strategy under the branch thread's name, or the
name its snapshot carries when the branch has none.

**The description is stated, or read off the root.** `graph.description` holds only a
description someone stated: an `UpdateStrategyMetaOp`, a build's `description=` or the
snapshot note. A rename sends the name alone, as WDK's strategy `PATCH` takes `name` and
`description` as separate keys, so a rename keeps the description. `domain/strategy/strategy_description.py` is
the one place the strategy's description is made: the stated one, else a sentence read off
the root the push sends ("Find transcript results for Predicted Signal Peptide."). The
snapshot, the strategy summary and every push read it from there. The read before every push
records the description WDK holds on `WDKSyncState.wdk_strategy_description`, a create and
a tree put send the description, and `sync.put_the_strategy_labels` sends the name and the
description WDK holds another value for, in one `PATCH`. A stored description that is only
such a sentence, with or without the snapshot note after it, is read back as not stated, so
a strategy stored before this rule takes the sentence of the tree it holds at its next push.
Writing the read-off sentence into `graph.description` was rejected: it froze the sentence
of the first root, and every later edit left the site and the sidebar on that root.

**A build does not name the strategy.** `build_strategy_from_spec` takes no name,
and the building pass holds no rename tool, so neither the spec's hydrated
title nor the execution agent can give the strategy a name the thread does not
hold. Until the title lands, a push names an unnamed thread's strategy after the
request the thread answers (`state.domain.original_request`, the text `framing_goal`
starts from; the turn's prompt only when the thread holds none), cut by
`naming.provisional_strategy_name`, and the title replaces that name. The web's
`requestName` cuts the thread's first message by the same rule: 60 code points, one
stated set of space characters, and `packages/spec/provisional_name_parity.json` holds
the cases both suites assert. A request with no words gives no name: the web then
shows `DEFAULT_STREAM_NAME` and a push sends the root step's label.

**A combine is named by its operator.** WDK names a step it receives without a
name after its search, so an unnamed combine read as
`boolean_question_TranscriptRecordClasses_TranscriptRecordClass` on the site.
Every combine Strategist builds carries `combine_display_name(operator)`, the
push sends it, an operator change renames a combine no researcher named, and a
commit names any combine that carries no name of its own, so a combine pushed
before the rule takes a name patch on the next edit. A name of the form
"<OPERATOR> combine", which an earlier release gave the combines it created, is a
generated name and is replaced the same way.
`packages/spec/operations_parity.json` `combine_labels` holds them and
the api suite asserts them. A label an earlier release gave ("Minus (reversed)",
"Colocated") is not a researcher's name either: `retired_combine_labels` holds
them, and a stored combine that carries one is named by its operator again. The
web names a step by the name the server sends (`stepName`, the step list and the compact tree)
and keeps no copy of the labels; a separation offer's tree and a run's sketch draw the
`words` each combine node carries (`StructureNode.words`, `separation_sketch.SketchNode.words`,
both `combine_words`). The site read keeps no name that equals the step's
search name.

That label is the name the site holds. A researcher reads an unnamed combine by what it
keeps: `step_label` gives `combine_words(operator)` ("In both", "In either", "In the first,
not the second"), and every line Strategist draws names a step through `step_label`, so a
change row, a summary row, the step list and the change tree never show an operator's label
or code. A step `duplicateStep` copies is named `combine_naming.copy_name(source)`, "<name>
(copy)", on Strategist and on the site alike, and the last change names such a step as copied
from its source, not as an added search.

# What was rejected

**Two tests for "unnamed".** The push treated the stored placeholder as no name while
the turn end treated any name as a name, so a thread `/open` made flipped its WDK name
between the request's and the placeholder on every turn and never took a title.
`scripts/check-wire-recordings.mjs` refuses a recorded strategy create or `PATCH` whose
name starts with the placeholder, in a cassette recorded from `NAMES_CHECKED_FROM` on;
older cassettes still carry it until they are recorded again.

**The AST name as the authority.** The first build ran before the title existed,
so it wrote the conversation's placeholder into the AST and onto WDK. The loader
read the AST name first, so the placeholder won over every later title, and
opening the strategy by id wrote it back onto the conversation.

**A stored column for the name WDK holds.** The read before a push already
fetches the strategy, so the name WDK holds is known when the push needs it;
a column would be one more copy to keep true.
