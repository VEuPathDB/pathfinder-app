---
type: Decision
title: A reply streams, and a draft the run discards is withdrawn
description: Explore and the single agent stream the model's text through a text part the runtime owns, rendered from the facts written before it; a draft the run discards is closed with a withdrawn mark that every reader skips, and a reply an output check may still send back is not shown until the run accepts it; holding every reply until the run ends and deleting a shown draft were rejected.
tags: [chat, streaming, lead, explore, facts]
generated: { by: claude-code/opus-5, at: 2026-12-01T00:00:00Z }
status: stable
---

# What was decided

A reply is shown while the model writes it (`ai/graph/_reply_stream.py::ReplyStream`).

- **Explore and the single agent** stream the model's own text (`ExploreReplyGate`; the Explore
  node's runner runs both). A draft closes as the reply when the run's
  result accepts it; it is withdrawn when a call starts in the same response, when the model
  starts a new text (a retry), when a step starts or ends, or on an error.
- **A reply a check may send back is held.** While an output check could still send the
  reply back, the gate shows none of it, and the accepted reply is written whole after the run.
  Each agent states when that is: `single/shared_pins.py::explore_may_send_back` while the turn
  is off topic (`TurnMarkers.off_topic`), and `single/agent.py::a_check_may_send_back` on the
  single agent while the turn owes a strategy check (`TurnMarkers.owes_a_check`). A reply after
  that check streams cleanly, and no turn holds streaming waiting for follow-up rows. So a
  sent-back reply is never shown, not even for the seconds before its withdrawn mark arrives.
  Whenever earlier draft text in the same turn was withheld before a tool call or validation
  retry, `pinned_unshown_prose_notice` and `turn_contract.CONTRACT_HEADING` tell the model
  that text was not shown to the researcher so the final reply stands on its own.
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
- A reply the stream did not show (a stop, a fallback, a card's reply) is written whole after
  the run, as before.

# Why

A turn spends most of its time writing the reply, and a researcher who reads nothing until it
ends cannot tell a slow turn from a stalled one. The log is append-only and the reply is
replayed from it, so a shown draft cannot be taken back by deleting rows; a mark on its end
is the one change every reader sees.

# Rejected

- **Hold every reply until the run ends.** It was the previous behaviour, and the waiting it
  causes is the reason for this change.
- **Delete a discarded draft's rows.** A live tail and a reconnect already delivered them.
