---
type: Decision
title: A turn shows the strategy change it made
description: Every turn whose writes changed the strategy ends on one data-strategy-change part, built by code from the revisions the turn wrote, which the web draws as one change line under the reply; the superseded badge and a separate history panel were rejected.
tags: [thread, strategy, strategy-revision, protocol]
generated: { by: claude-code/opus-5.5, at: 2026-12-05T00:00:00Z }
status: stable
---

# What was decided

A turn that changed the strategy ends on one change line, like one commit in a log. A turn that
changed nothing shows none.

- **Where the change comes from.** `strategy_revisions` already keeps one row per write, named by
  the turn's message, and each row's AST carries the step counts of that write. The change is the
  diff between the turn's last revision and the last revision written before the turn's first
  one (`StrategyRevisionRepository.named_by`, `before_the_turn`).
- **Which genes moved.** Each revision row may keep the gene ids of its root step
  (`strategy_revisions.root_genes`, `domain/root_genes.py::RootGenes`): every id when the root
  lists at most `STEP_IDS_CAP` (5,000) and the read returned as many ids as the count, else the
  count alone; the cap and the read count genes, not transcript rows. Every write to the site
  goes through the commit path (`commit_tree`, `drop_the_tree`), and its site API is opened only
  after `services/strategies/turn_genes.py` reads the root of the revision the turn opened on,
  once per turn (`TurnWrites.site_written`), unless that row already keeps its genes, because a
  write can patch that step in place or delete it. A turn that changed the strategy without
  writing to the site, such as a clear, reads that root in the epilogue, where the site still
  holds it unchanged. The epilogue reads the root of the turn's last revision
  and keeps it on that row, so the next turn opens on genes already kept and reads nothing
  first. The part carries `added` and `dropped` (`GeneMoves`: a count, the ids, and `tooLarge`);
  when either root is past the cap both carry no count and no ids, and when either root was not
  read the part carries neither, so the line shows the counts before and after alone. A partial
  list is never sent.
- **One home for the diff.** `domain/strategy/ast_diff.py` marks each step of the new tree
  `added`, `changed`, `rewired` (its inputs moved) or `kept`, by step id, and lists the removed
  steps. `domain/last_change.py` reads the same diff for the facts line.
- **One home for the words.** `domain/strategy_change.py` builds the part: a changelog row per
  added, changed or removed search (an added row lists its values, a changed row every moved
  parameter as `<name> <old> -> <new>`, an operator change as `Intersect -> Union`), the headline
  (the one row when there is one, else counts by kind: "Added 1 step, changed 1, removed 1"), the
  version's steps with their counts and marks, and the root count before and after. Parameter
  names and vocabulary labels come from the search's sheet on the site
  (`services/strategies/turn_change.py` reads the sheets of the added and changed searches);
  a search whose sheet is not read shows its parameter names. Neither row lists a hidden or
  site-set parameter (`_Labels.shown_in_order`), or a step input, list or value whose kind was
  never read (`domain/strategy_change.py::_INPUT_KINDS`), and the part is the same for the owner
  and a share viewer.
- **When it is written.** Strategist's turn epilogue (`assistants/strategist_spec.py`,
  `strategy_change_chunks`) writes it after the graph, so a live stream, a reload and a share
  link read the same part. The turn runner names the epilogue's reads by the turn's message.
  A stopped turn restores the strategy and deletes the revisions it wrote, so it shows no line.
- **How it draws.** Under the reply and before the follow-up rows
  (`content/parts/StrategyChangeLine.tsx`): a one-line shape of the version
  (`features/strategy/graph/utils/changeShape.ts`), the headline with its verbs colored by kind,
  the step count and the count before and after, which the server writes
  (`StrategyChange.steps_text`, `count_text`). A first build of one step reads "Started with
  <step>", of several "Built the strategy", so the headline never repeats the step count. The
  genes a change moved read from `added_text` and `dropped_text`, and a side that moved no gene
  is not drawn. A shape over six steps keeps the marked steps,
  their leaf neighbours and the combines that hold them, folds every other branch to "+N", and
  draws a nested combine in parentheses. Only the newest line in the thread carries "now", and
  only it carries the result line's links, Download CSV (absent on a shared thread, whose viewer
  cannot open it) and the
  site's result table (`ResultLine.tsx::ResultLinks`); a turn with a change line draws no
  separate result line. Opened, the line lists the changelog and the compact tree of that
  version with the changed steps marked. The line offers no way back to an old version.
  The opened line also shows "+N genes" and "-M genes"; each opens by click, tap or keyboard to
  its ids, with Copy (one id per line) and Download (a `.txt` made in the browser), which also
  show on hover and focus. An id links to its record page only when the reply's
  `data-reply-links` vouched for that page. A result past the cap reads "Too many genes to list".
- **What a share shows.** The change as its owner saw it, gene ids included
  ([a share shows the thread as its owner saw it](a-share-shows-the-thread-as-its-owner-saw-it.md)).

# Rejected

- **The superseded badge** ("Superseded - strategy changed since this answer"). It said only
  that an answer was old, never what changed or what the counts became, and it read every
  earlier answer as a warning. The badge, its `data-strategy-revision` part and the epilogue
  that wrote it are deleted.
- **A separate history panel.** It would sit away from the turn that made each change, so a
  researcher would match a version to a reply by hand, and it would repeat the strategy view
  the rail already holds.
- **Building the line in the browser.** The words would live away from the typed diff, and the
  share view, the live stream and a reload would each repeat the rule.
- **Reading the genes before the turn at its start.** It costs a read on every turn, Explore
  turns included, and delays the turn's first part; the read before the first write costs one
  only on a turn that writes, and only when the row does not keep its genes.
- **Reading the genes before the turn in the epilogue.** A write patches a step in place, so a
  read after the turn returns the new result under the old step id and shows no change.
- **Storing only the added and dropped ids.** The root's ids on each row give the same diff and
  are also the next turn's before, so no turn reads them twice.
- **"Go back to this version" on each line.** A restore of any older version, applied by code
  like a follow-up row, would replace the whole strategy from a line the researcher may not
  have read closely; `undo_last_change` stays the only way back.
