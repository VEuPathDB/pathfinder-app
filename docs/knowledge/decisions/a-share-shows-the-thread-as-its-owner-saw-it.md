---
type: Decision
title: A share shows the thread as its owner saw it
description: A share link shows the whole thread as its owner sees it, gene set and upload names, account reads and step inputs included, and the share dialog says so; only the owner's handles and the downloads a viewer cannot open are left out. The masking of account reads, private inputs, uploads and gene diffs, and the box that lifted it, were deleted.
tags: [conversations, sharing, privacy]
generated: { by: claude-code/opus-5.5, at: 2026-12-05T00:00:00Z }
status: stable
---

# What was decided

A share link (`a-conversation-is-shared-by-a-link.md`) shows the thread exactly as its owner
sees it, in the snapshot, in the strategy context and in a copy. That includes what a tool read
from the owner's account, the names and ids of gene sets and uploads, the values a step takes as
input, a step's reasons, filters and analyses, the site's own words on a failed step, and the gene
ids a change moved.

The share dialog says, in one sentence above its boxes: "Anyone with the link sees everything in
this conversation, including gene set and upload names and what it read from your account."

Two things still stay out, because they would not work for a viewer:

- **The owner's handles.** `services/conversations/shared_context.py` clears the WDK strategy and
  step ids, the WDK and study links, the gene set id, the spend and the thread ids. A copy drops
  the owner's control sets and gene sets from its saved state.
- **Downloads the viewer cannot open.** The routes that make the owner's files (the result export
  and the gene set file) answer only the owner. The web hides every such link in a read-only
  thread through one rule, `readOnlyThread.ts::useOwnerFilesShown`: Download CSV on the change
  line and the export file part.

Credentials and the server's access control do not change.

# Why

- The owner chooses whom to share with, and a share can need a password that Strategist makes.
- The masking hid names, not data: a viewer still read the counts, the searches and the results
  that the hidden lists had produced.
- The masking was a second view of every part, kept in step with the first by hand. Each new part
  or tool needed a rule, and a missed rule leaked a name while the dialog promised it was hidden.

# What was replaced

- `domain/owner_reads.py`: an owner-read tool kept its call and lost its input, output and
  result line; recalled memories were emptied; a chunk that named an upload was scrubbed.
- `domain/private_inputs.py` and `domain/account_datasets.py`: a step's dataset inputs, an
  upload study and every reason, filter or analysis value that named one were withheld from the
  strategy context, and the rail marked the step "Private list".
- `StrategyChange.private_input` and `for_a_viewer`: a change over a private input lost its gene
  ids.
- The "Include what it read from your account" box (`conversation_shares.include_account_reads`,
  dropped by the migration `2026_12_05_0003`).

# What was rejected

- **Keeping the box, off by default.** It promised a privacy the snapshot could not keep, since
  every new part needed its own rule.
- **Masking names inside the text of a reply.** The reply is the model's prose; a name in it is
  found only by matching strings, which misses rewordings.
