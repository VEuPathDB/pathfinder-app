---
type: Decision
title: A turn shows its work as lines the server builds
description: Every turn writes one work line per tool call, in stream order, in a data-work-lines part per run of calls between talk and thoughts, built in the turn runner from each call's words, reason and the action and result its summary sends apart; the web draws each group where it sits in the stream and no longer builds a trace of its own. Folding reads into the write they led to and grouping reads by kind were rejected.
tags: [thread, trace, tools, protocol]
generated: { by: claude-code/opus-5.5, at: 2026-12-06T00:00:00Z }
status: stable
---

# What was decided

A turn's tool calls read as work lines: one line per tool call, in the order the calls
arrived, as a coding assistant shows each step it takes. No line folds into another and no
lines group by kind. A line carries its parts apart, so no client splits a sentence: `action`
(what the call did, in the site's terms, or what it is doing while it runs), `result` (what it
returned, or "Declined" or "Did not finish") and `reason` (the short reason the agent gave). The web draws the action, the reason on its own muted line under it,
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
  writer sends (`ai/conversation/tracking_writer.py`, `TrackingWriter`), so every assistant's turn, the audit's
  included, gets lines. Text and a thought with text both start a new group, and each group
  is one `data-work-lines` part with the id `work-lines-<its first call id>`, so it draws
  where that call arrived and a thought draws between the lines around it. A call stays in
  the group it ran in. After each tool chunk and each `data-tool-summary` that changes a
  group's lines, it writes that group's part again, so the reducer replaces it in place.
  The tool chunks and a search's wait reach a group from different tasks, so one lock in
  the writer holds each computation of the lines and its write together, and the newest
  lines land last. A
  turn that parks a card or a background task moves the calls still open into one group of
  their own; the resumed turn announces them again first, so it writes the same id and
  settles them in place. A call whose search waits for a site carries the words on its own
  line (`WorkLine.waiting`), drawn in place of its seconds until the search starts. The
  lines of one group are `domain/work_lines.py` (`WorkLines.of`,
  one `WorkLine.of` per call), pure. A thread stored before this keeps its lines: a stored
  line with several `callIds` still draws and opens to all of its calls, and the folded
  `lookups` text it carried is dropped when it is read.
- **Words from typed facts.** One declaration per tool (`ToolDeclaration`, in
  `ai/agents/tool_reads.py`, `tool_account_reads.py`, `tool_audit_reads.py`, `tool_searches.py`
  or `tool_actions.py`) gives its effect and its words (`ToolWords`: the past tense, the
  target, the form while it runs and the base form); `ai/agents/tool_declarations.py` joins
  them, and `TOOL_EFFECTS` and `TOOL_WORDS` are read from it. `ASKS` (cards and rows) draw no
  line (`ToolEffect.draws_a_line`); every other effect draws one line per call.
- **A declined or failed call says so.** Its result reads "Declined" or "Did not finish" with
  its own status. Its action is the tool's base form ("Remove a step", "Build the strategy"),
  never a past tense the call did not earn, and every declaration names that form
  (`ToolWords.base`; `ToolDeclaration` refuses one without it). A call refused at its
  arguments (`tool-input-error`) or at its run keeps its own line with the status
  `corrected`, before the line of the call the model sent again. While a call runs its line
  says what it is doing ("Building the strategy", "Reading a gene record"), and every tool
  that draws a line declares that form; a tool whose target is one argument names it
  (`ToolWords.named_by`: "Reading a gene record: PF3D7_0100100"). While a card waits it says
  so ("Waiting for your answer before building the strategy"). A summary on an open call
  never settles it: only the output or the card's request does, so a card's question never
  reads as done. After the turn, the web keeps a line running while a background task of its
  tool has not completed. A resumed turn knows the parked call because the stream announces
  it again from the parked call it resumes.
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
  line colors its action and its result too. With raw tool calls on, a line opens to its own
  call (`TraceRow`, matched by `callIds`) behind a muted count of them.
  A reasoning part draws in its place too (`content/ThinkingLine.tsx`): the icon of the
  turn's model and a shimmered "Thinking..." while it streams, then one folded line with the
  same icon, muted and still, named by the summary's leading bold line (`thoughtHeading`),
  or else by its first sentence, cut to 80 characters; a line of markdown symbols alone is
  skipped for the next sentence, and a summary with no sentence is named "Reasoning". It
  opens to the rest of the summary as markdown, so a title shows once. The model is the
  last one the turn named in a `data-turn-status` or `data-lead-usage` part
  (`content/turnModel.ts`), and a local or unknown model draws no icon. Both live lines and
  the finished thought draw through one component (`content/ModelLine.tsx`), and both live
  lines read one clock (`content/liveClock.tsx`): the seconds since the message last gained
  a part or its last part changed status, written by `statusLineWith` once the turn is quiet
  for 10 seconds. A turn shows one live status line, and each running call keeps its own
  time: two calls that run at once each count their own seconds. One predicate decides the
  status line (`content/liveLine.ts`): a turn status other than thinking ("Queued", a wait
  outside any call) stays shown; otherwise a reasoning part that streams last draws the
  "Thinking..."; a running work line or reply text that streams last draws no status line,
  since it moves already; and otherwise the status line says
  "Thinking...", as in the gap before any part and while a held reply is written after a
  finished thought. A thought that still streams but is no longer last draws as a finished
  one. Thoughts with nothing
  drawn between them are one thought (`content/thoughtRun.ts`): the first one draws all their
  texts in order, named by its own title, and each later summary keeps its title as a bold
  line in the body. A line between two thoughts keeps them apart. A part draws nothing when its renderer is `noRender`, a group has no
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

- **The web builds the lines from the tool parts.** Two clients would each need the words and
  the reasons, and the audit page would draw a different trace.
- **Reads folded into the write they led to, and reads grouped by kind.** Each read before a
  write folded into that write's line as a muted list behind a toggle ("looked up 4
  searches"), and reads no write followed grouped by their words ("Read 3 gene records").
  Lines vanished mid-turn: a read drew its own line until the first write landed, then
  disappeared into it. A folded call was hidden behind the toggle, and a grouped line
  showed only the last result of its group, so a researcher could not see what each call
  did or returned.
- **A second model call to summarise the turn.** It costs a request per turn and can state a
  count no tool returned.
- **Facts from the turn's facts part.** That part states the turn's result as a whole, not
  which call measured each count, so a line would have to guess its number. Each tool's own
  summary states what that call measured, and the lines use the summaries alone.
- **One summary sentence that the line splits.** A client that cuts "Searched X: 479 genes"
  at its punctuation reads a search name with a colon in it as two parts; the tool knows
  which is which, so it sends them apart.
- **Deciding which calls draw a line by a list of tool names.** A new tool would draw wrong until someone found the
  list; its effect is already declared once.
- **A required reason with no digit, sent back as a retry.** The schema is not strict, so a
  model that ends a long call on an optional field leaves the reason out, and every retry
  sends the same call again until the turn stops. Strain names carry digits, so the ban sent
  back routine lookups. The label never decides whether the work runs.
