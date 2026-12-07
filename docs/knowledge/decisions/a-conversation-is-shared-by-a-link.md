---
type: Decision
title: A conversation is shared by a link
description: The owner of a conversation can make one link that shows it read-only and live, exactly as the owner sees it, open to anyone with the link or behind a generated password, with an optional copy into the viewer's own account; snapshot links, owner-typed passwords and copies that stay branches of the source were rejected.
tags: [conversations, sharing, privacy]
generated: { by: claude-code/opus-5.5, at: 2026-11-09T00:00:00Z }
status: stable
---

# What was decided

A conversation has at most one share link (`conversation_shares`, keyed by the conversation).
The owner makes, changes and ends it from the Share button at the top of the conversation
(`PUT`, `GET`, `DELETE /api/v1/conversations/{id}/share`). The link names a random token and
opens `/shared/<token>`, inside the website that frames Strategist.

- **Who can open it.** With "Anyone with the link can open it" ticked, the token is enough.
  Otherwise the link needs a password Strategist generates (`POST .../share/password` makes a new
  one, which locks out the old). The password is shown once and stored as its SHA-256; the
  viewer's page sends it in the `X-Share-Password` header.
- **What a viewer sees.** The thread exactly as its owner sees it, read-only
  ([a share shows the thread as its owner saw it](a-share-shows-the-thread-as-its-owner-saw-it.md)):
  the messages, the trace, the figures and the cards, what it read from the owner's account,
  gene set and upload names and the strategy's inputs, with every control that acts (branch,
  edit, rate, regenerate, approve, a row, save, publish, delete, open the study, open a memory)
  and every download the viewer cannot open left out. With "Include the strategy and its
  context" ticked (`conversation_shares.include_context`, on for a new link),
  `GET /api/v1/shared/{token}/context` serves the thread's strategy and its bound study for a
  read-only rail; it refuses with 403 `SHARE_CONTEXT_NOT_SHARED` when the box is cleared. The
  page reads it again when the head's cursor or `strategyRevision` moves. The rail panels read
  one `RailSource` (`features/conversation/rail/railSource.ts`); a viewer's has no owner, so the
  panels offer no edit, run, refresh, note, task, share or site link.
  `services/conversations/shared_context.py` withholds only the owner's handles, which open
  nothing for a viewer: the WDK strategy and step ids, the WDK and study links, the gene set id,
  the spend and the thread ids; the conversation id is one derived from the token. The owner's
  notes and tasks are not shared. A viewer needs no sign-in. A copy drops the owner's control
  sets and gene sets from its saved state, since they work only in the owner's account.
- **Live.** The page asks `GET /api/v1/shared/{token}` every few seconds for the end of the
  thread's completed history and whether a turn is running, and reads the thread again
  (`GET /api/v1/shared/{token}/snapshot`) when that end moves. A running turn shows as a line
  that the owner's conversation is answering, and the turn itself appears when it completes.
- **Copying.** With "Let viewers copy it" ticked, a signed-in viewer can make a copy
  (`POST /api/v1/shared/{token}/copy`). The copy is a branch of the whole thread made for the
  viewer's account: the viewer's own WDK strategy and study document, the owner's notes and
  history up to the copy, and no parent link, so the owner's thread tree and its cascading
  delete never reach the viewer's copy. The copy's saved state is rewritten for its new account
  (`assistants/copies.py`): `StrategyDomainState.for_another_account` drops the owner's control
  sets, attached controls, separation offers, gene sets and memory counts, and the
  checkpoint's recalled memories are emptied, since a copy's turns run for the viewer. The copy
  keeps the thread's model history, account reads included, so its assistant reads what the
  owner's turns read, and the dialog's copy box says so
  ([a thread carries its model history](a-thread-carries-its-model-history.md)). Only Strategist's own threads can be copied. A copy waits for a settled
  thread, and its refusals speak to the viewer.
- **Links made before the context box.** A link made before the box existed keeps the context
  out, since its owner never saw the box; the head (`GET /api/v1/shared/{token}`) says whether a
  link carries it and names the strategy revision, so a viewer reads the context again when the
  owner edits the strategy with no new turn.
- **Ending it.** Stop sharing deletes the row; the old link then answers 404. Deleting the
  conversation deletes its link.

# Why

Researchers send a conversation to a colleague to show how an answer was reached. The colleague
reads it where it was written, sees it continue, and takes their own copy to work from. A
generated password keeps a link that is pasted somewhere public from opening it, without asking
the owner to invent a secret.

# What was rejected

- **A snapshot taken when the link is made.** The owner wants the colleague to see the thread
  continue; a frozen copy would need a new link after every turn.
- **Streaming a running turn to the viewer.** It needs the event tail behind a share token and a
  second chat runtime on the page; a completed turn a few seconds late serves a reader.
- **A password the owner types.** A generated one is long enough that the share routes need no
  attempt limit.
- **A copy that stays a branch of the source.** A branch hangs under its source and is deleted
  with it; a copy belongs to another account and must outlive the owner's thread.
- **Extending the snapshot route.** `EventsSnapshot` is the runtime's wire model in
  `assistant_core`, so Strategist-only state on it would need a library change, and it would be
  read again with every cursor move.
