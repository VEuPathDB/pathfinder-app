---
type: Decision
title: A reply streams, and a draft the run discards is withdrawn
description: Explore streams the model's text and the Lead streams the prose field of the call it answers with, each through a text part the runtime owns, rendered from the facts written before it; a draft the run discards is closed with a withdrawn mark that every reader skips; the answer call stays in the trace without its prose; holding the reply until the run ends, deleting a shown draft, and logging the call's prose were rejected.
tags: [chat, streaming, lead, explore, facts]
generated: { by: claude-code/opus-5, at: 2026-12-01T00:00:00Z }
status: stable
---

# What was decided

A reply is shown while the model writes it (`ai/graph/_reply_stream.py::ReplyStream`).

- **Explore** streams the model's own text (`ExploreReplyGate`). A draft closes as the reply
  when the run's result accepts it; it is withdrawn when a call starts in the same response,
  when the model starts a new text (a retry), when a step starts or ends, or on an error.
- **The Lead** answers with one call, `LEAD_ANSWER_TOOL` (`ai/lead/lead_agent.py`), whose
  arguments put `prose` last (`LeadResponse`). `ai/graph/_lead_reply_gate.py::LeadReplyGate`
  reads the arguments as they arrive, partial JSON included, and streams the growth of
  `prose`. Before the first word it asks the contract's rules that read no prose
  (`turn_contract.refuses_before_the_prose`, which charges nothing) and whether the answer owes
  the runtime check (`owes_a_check`); a yes to either streams nothing of that attempt. The draft
  closes as the reply when the call's output is accepted, the run's result holds the answer and
  no check is owed; a refused call withdraws it. The answer call keeps its rows in the trace,
  so a correction still reads as corrected ([a refused call reads as
  corrected](a-refused-call-reads-as-corrected.md)), but never its prose: its argument deltas
  are not written, its input is written as the typed answer less `prose`, and a call whose
  arguments are no answer is written with no input and a fixed refusal sentence. The model's
  own text is never written.
- **Withdrawn mark.** A discarded draft keeps its rows, and its `text-end` carries
  `providerMetadata.strategist.withdrawn = true` (`domain/withdrawn_text.py`). The reducer and
  the AI SDK copy it onto the text part. The web renders nothing of it and leaves it out of
  copy and export (`lib/conversations/withdrawnText.ts`); the eval extract and the devtools
  transcript read the reply through `ShownText`, which leaves it out.
- **Facts first.** The first word of a draft writes the facts and links parts it is rendered
  from (`_lead_facts.preview_the_facts`). Each part carries one id per turn
  (`_facts_parts.FactsParts`), so the facts settled when the run ends replace it in place, and
  a part that did not change is not written again. `[record:ID]` references are held until
  they close and rendered by `domain/reply_note.py::NoteStream`, whose output equals
  `render_note` of the whole note.
- **A request sent again.** A model request the library sends again after an empty, unusable or
  transient response is retried before its stream reaches the gates, so no draft of a replaced
  attempt is shown; a stream cut off before its end fails the run, and its draft is withdrawn
  on the error ([a failed model request is sent again before anything of it is
  shown](a-failed-model-request-is-sent-again-before-anything-is-shown.md)).
- A reply the stream did not show (a stop, a fallback, a card's reply, an answer the check
  replaced, a clipped prose) is written whole after the run, as before.

# Why

A turn spends most of its time writing the reply, and a researcher who reads nothing until it
ends cannot tell a slow turn from a stalled one. The log is append-only and the reply is
replayed from it, so a shown draft cannot be taken back by deleting rows; a mark on its end
is the one change every reader sees.

# Rejected

- **Hold the reply until the run ends.** It was the previous behaviour, and the waiting it
  causes is the reason for this change.
- **Delete a discarded draft's rows.** A live tail and a reconnect already delivered them.
- **Log the answer call's prose.** The previous stream wrote every chunk of `final_result`,
  so the unrendered prose, its `[record:ID]` references and every draft the contract refused
  reached the log and the web as a tool part.
- **Drop the answer call from the log.** The trace then loses the corrected row a refused
  answer shows, and the researcher no longer sees why the reply was written again.
