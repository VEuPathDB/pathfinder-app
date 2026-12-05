---
type: Decision
title: A turn shows its work as lines the server builds
description: Every turn writes a data-work-lines part per group of calls, built in the turn runner from each tool call's effect, words, reason and the action and result its summary sends apart; the web draws each group where it sits in the stream, between the turn's talk, and no longer builds a trace of its own.
tags: [thread, trace, tools, protocol]
generated: { by: claude-code/opus-5.5, at: 2026-12-05T00:00:00Z }
status: stable
---

# What was decided

A turn's tool calls read as work lines: one line per action a researcher would recognise. A
line carries its parts apart, so no client splits a sentence: `action` (what the call did,
in the site's terms, or what it is doing while it runs), `result` (what it returned, or
"Declined" or "Did not finish"), `lookups` (the reads folded into it) and `reason` (the short
reason the agent gave). The web draws the action, the reason on its own muted line under it,
and the result under both. Where one line has room for a call (a raw call row, a card's question), it reads the
action and the result joined by a comma (`thread/callLine.ts`); a task row reads the result.

```
Searched PlasmoDB: Genes with a signal peptide
  to find secreted candidates
  479 genes
```

- **Each tool states its action and its result.** `data-tool-summary` carries `action` and
  `result` as two fields (protocol 3.0.0), and `with_summary(value, action=..., result=...)` is
  the one way a tool writes them. The action is a past-tense sentence that names the call's
  target in the site's terms (the search's display name, the step's name, the gene id); the
  strategy is "the strategy" and its result step "the result", never the strategy's name
  (often the researcher's own sentence) or a WDK id, so an action is short and needs no cut;
  the result is what came back, and a count lives only there, in the noun the record type
  is counted in (`counted_records`). `WorkCall` takes the action and the
  result of a settled call from its summary as they are, so no code reads a count out of a
  sentence.

- **One home.** `ai/conversation/work_log.py` (`WorkLog`) watches every chunk the turn runner's
  writer sends (`turn_runner.py`, `_TrackingWriter`), so every assistant's turn, the audit's
  included, gets lines. Text and a thought with text both start a new group, and each group
  is one `data-work-lines` part with the id `work-lines-<its first call id>`, so it draws
  where that call arrived. Lookups fold into the next action across a thought but not across
  text: they draw in the group of that action, after the thought, and a group whose calls all
  moved writes no lines. Lookups that no action follows stay in the group they ran in. After
  each tool chunk and each `data-tool-summary` that changes a group's lines, it writes that
  group's part again, so the reducer replaces it in place. A turn that parks a card or a background task moves
  the calls still open into one group of their own; the resumed turn announces them again
  first, so it writes the same id and settles them in place. The lines of one group are
  `domain/work_lines.py` (`WorkLines.of`), pure, and `WorkCall.leads` decides which call
  ends a fold.
- **Grouping from typed facts.** One declaration per tool (`ToolDeclaration`, in
  `ai/agents/tool_reads.py`, `tool_account_reads.py`, `tool_audit_reads.py`, `tool_searches.py`
  or `tool_actions.py`)
  gives its effect and its words;
  `ai/agents/tool_declarations.py` joins them, and `TOOL_EFFECTS` and `TOOL_WORDS` are read
  from it. Each effect has a role: `READS` and `WATCHES` are lookups,
  `ASKS` (cards and rows) draw no line, everything else is an action. A lookup folds into the
  next action ("looked up 4 searches"); lookups no action follows group with calls
  of the same words ("Read 3 gene records").
- **A declined or failed action keeps its own line.** Declining a write is the researcher's
  decision and a failed write is a thing they must know, so neither folds into the action
  after it: its result reads "Declined" or "Did not finish" with its own status, at every
  level. Its action is the tool's base form ("Remove a step", "Build the strategy"), never a
  past tense the call did not earn, and every declaration names that form (`ToolWords.base`;
  `ToolDeclaration` refuses one without it). Only a call the model corrected and sent again
  folds into the next action: one refused at its arguments (`tool-input-error`) or at its run.
  While a call runs its line says what it is doing ("Building the strategy", "Reading 2 gene
  records"), and every tool that draws a line declares that form; a tool whose target is one
  argument names it (`ToolWords.named_by`: "Reading a gene record: PF3D7_0100100"). While a
  card waits it says so ("Waiting for your answer before building the strategy"). A summary on an open call never settles it: only the output
  or the card's request does, so a card's question never reads as done. After the turn, the web
  keeps a line running while a background task of its tool has not completed. A resumed turn knows
  the parked call because the stream announces it again from the parked call it resumes.
- **A count states only what returned.** One predicate, `WorkCall.counts`, leaves out a call
  that failed, was refused or was declined, and both the folded lookups and a read line count
  through it. Every lookup names the arguments that identify its target (`ToolWords.by`), so
  two reads of one gene or of the strategy count one target. A group with more calls than
  targets says its number ("Read 1 gene record", "Checked 1 gene model"), except a tool whose
  target is fixed ("Read the strategy"). A group that read one target shows the result of its
  last call, so a check run again says what the last run found. Reads that all missed say how many ("Read 3 gene
  records", with the result "Did not finish").
- **The reason.** `ToolReasons` (`ai/capabilities/tool_reasons.py`) adds an optional `reason`
  field as the first property of every tool schema, so a model that writes in order states it
  before a long argument. A call is never refused over its reason: a missing one, a long one
  or one that is not text still runs, and the field is removed before the tool's own
  validation. The line shows the reason as the model wrote it, cut to one line of at most 80
  characters, in its own `reason` field. A count on a line is the result's job: `result` comes
  only from the tool's own summary, so a number in a reason (a strain such as 3D7 or ME49)
  stays the model's words under the action.
- **A turn reads as a timeline.** The message draws its parts in stream order: talk, a group,
  talk, a group, the answer. `data-work-lines` renders through the content map as
  `WorkGroup` (`thread/Trace.tsx`), so each group sits where its part first arrived, and the
  web never regroups. A group lists its lines, each a `●` mark and the `action`, the `reason`
  on its own muted line under it, and the `result` on an indented `⎿` line under that; a line with no
  result has no `⎿` line, and a running line holds there the seconds since its group first
  drew. The mark takes its color from the state alone (`LINE_TONES`); a failed or declined
  line colors its action and its result too. A line opens to its folded `lookups` and, with
  raw tool calls on, to its own calls (`TraceRow`, matched by `callIds`) behind a muted count
  of them.
  A reasoning part draws in its place too (`content/ThinkingLine.tsx`): a pulsing `✻`
  "Thinking..." with its seconds while it streams, then one folded `✻` line named by the
  summary's leading bold line (`thoughtHeading`), or "Thought" when it has none, which
  opens to the rest of the summary as markdown, so a title shows once. Thoughts with nothing
  drawn between them are one thought (`content/thoughtRun.ts`): the first one draws all their
  texts in order, named by its own title, and each later summary keeps its title as a bold
  line in the body. A part draws nothing when its renderer is `noRender`, a group has no
  lines, a tool call has no card or approval, or text is empty; a thought still streaming
  stays apart until it ends. There is no
  turn-level fold. The result line, the follow-up rows and the usage line (`UnderReply`)
  wait until the message stops streaming, then draw after its last part.
  Exhibits a tool produced (control tests, an EDA subset, recalled memories) draw where they
  arrived, right after the group that ran the tool; the parts that state the turn as a whole
  stay in one end-of-turn summary
  ([a turn's records sit in a summary below the reply](a-turns-records-sit-in-an-appendix-below-the-reply.md)).
- **The agents know what the lines leave out.** The lines show what was done, not the agent's
  judgment: why it chose a search, what a result told it or ruled out, what it is not sure
  of, nor a tool's note, so a note that says what the researcher can do next is given in the
  reply with its links. `ai/agents/turn_reader.py` (`WHO_READS_YOUR_TURN`) describes that reader and that gap
  once, and the single agent and Explore append it through `with_turn_reader()`, before the
  vocabulary rule. It sets no length and no rule to narrate; each agent keeps one line of its
  own under "How you write".

# Rejected

- **A rule to narrate every call.** It writes filler on each lookup, the same trap as a rule
  per case; the section names the reader and leaves when to talk to the model.

- **The web builds the lines from the tool parts.** Two clients would each need the grouping,
  the words and the reasons, and the audit page would draw a different trace.
- **A line per tool call, as the old trace drew.** A build turn read as twenty rows of
  lookups the researcher never asked about.
- **A second model call to summarise the turn.** It costs a request per turn and can state a
  count no tool returned.
- **Facts from the turn's facts part.** That part states the turn's result as a whole, not
  which call measured each count, so a line would have to guess its number. Each tool's own
  summary states what that call measured, and the lines use the summaries alone.
- **One summary sentence that the line splits.** A client that cuts "Searched X: 479 genes"
  at its punctuation reads a search name with a colon in it as two parts; the tool knows
  which is which, so it sends them apart.
- **Grouping by a list of tool names.** A new tool would draw wrong until someone found the
  list; its effect is already declared once.
- **A required reason with no digit, sent back as a retry.** The schema is not strict, so a
  model that ends a long call on an optional field leaves the reason out, and every retry
  sends the same call again until the turn stops. Strain names carry digits, so the ban sent
  back routine lookups. The label never decides whether the work runs.
