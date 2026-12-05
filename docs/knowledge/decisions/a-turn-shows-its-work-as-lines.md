---
type: Decision
title: A turn shows its work as lines the server builds
description: Every turn writes a data-work-lines part, built in the turn runner from each tool call's effect, words, reason and summary; the web draws it under the reply at three levels and no longer builds a trace of its own.
tags: [thread, trace, tools, protocol]
generated: { by: claude-code/opus-5.5, at: 2026-12-05T00:00:00Z }
status: stable
---

# What was decided

A turn's tool calls read as work lines: one line per action a researcher would recognise, in
two parts, the facts the tool's own summary states and the short reason the agent gave.

> Searched PlasmoDB: Genes with a signal peptide, 479 genes, to find secreted candidates

- **One home.** `ai/conversation/work_log.py` (`WorkLog`) watches every chunk the turn runner's
  writer sends (`turn_runner.py`, `_TrackingWriter`), so every assistant's turn, the audit's
  included, gets lines. After each tool chunk and each `data-tool-summary` that changes a
  line, it writes the whole `data-work-lines` part again under one id, so the reducer
  replaces it in place. The grouping is `domain/work_lines.py` (`WorkLines.of`), pure.
- **Grouping from typed facts.** `TOOL_EFFECTS` (`ai/agents/tool_vocabulary.py`) gives each
  tool an effect and each effect a role: `READS` and `WATCHES` are lookups, `ASKS` (cards and
  rows) draw no line, everything else is an action. A lookup folds into the next action that
  succeeds ("looked up 4 searches"); a lookup no action follows groups with calls of the same
  words ("Read 3 gene records"). `TOOL_WORDS` (`ai/agents/tool_words.py`) holds each tool's
  verb and nouns, and a test holds it total over `TOOL_EFFECTS`.
- **The reason.** `ToolReasons` (`ai/capabilities/tool_reasons.py`) adds a `reason` field to
  every tool schema, required on a tool that searches or writes and optional on a read. It
  holds no digit: a count or a name is the facts' job. A reason with a digit, or a missing
  one, is a retry the model sees; the field is removed before the tool's own validation.
- **Three levels in the web.** `thread/Trace.tsx` draws the part under the reply, after the
  gene preview and before the follow-up rows. Closed, it reads the first line and "and N more
  steps". Open, it lists the lines with their lookups. With raw tool calls on, each line
  opens into its own calls (`TraceRow`), matched by `callIds`. A later part's line replaces an
  earlier one that shares a call id, so a resumed card reads once. The usage line sits on the
  closed row.

# Rejected

- **The web builds the lines from the tool parts.** Two clients would each need the grouping,
  the words and the reasons, and the audit page would draw a different trace.
- **A line per tool call, as the old trace drew.** A build turn read as twenty rows of
  lookups the researcher never asked about.
- **A second model call to summarise the turn.** It costs a request per turn and can state a
  count no tool returned.
- **Grouping by a list of tool names.** A new tool would draw wrong until someone found the
  list; its effect is already declared once.
