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
  one (`StrategyRevisionRepository.named_by`, `before_the_turn`). No new column is stored.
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
  a search whose sheet is not read shows its parameter names. A private input
  (`domain/private_inputs.py`) never shows a value, so the part is the same for the owner and a
  share viewer.
- **When it is written.** Strategist's turn epilogue (`assistants/strategist_spec.py`,
  `strategy_change_chunks`) writes it after the graph, so a live stream, a reload and a share
  link read the same part. The turn runner names the epilogue's reads by the turn's message.
  A stopped turn restores the strategy and deletes the revisions it wrote, so it shows no line.
- **How it draws.** Under the reply and before the follow-up rows
  (`content/parts/StrategyChangeLine.tsx`): a one-line shape of the version
  (`features/strategy/graph/utils/changeShape.ts`), the headline with its verbs colored by kind,
  the step count and the count before and after. A shape over six steps keeps the marked steps,
  their leaf neighbours and the combines that hold them, folds every other branch to "+N", and
  draws a nested combine in parentheses. Only the newest line in the thread carries "now", and
  only it carries the result line's links, Download CSV (absent on a shared thread) and the
  site's result table (`ResultLine.tsx::ResultLinks`); a turn with a change line draws no
  separate result line. Opened, the line lists the changelog and the compact tree of that
  version with the changed steps marked. The line offers no way back to an old version.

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
- **"Go back to this version" on each line.** A restore of any older version, applied by code
  like a follow-up row, would replace the whole strategy from a line the researcher may not
  have read closely; `undo_last_change` stays the only way back.
