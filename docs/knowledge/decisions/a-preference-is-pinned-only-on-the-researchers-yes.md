---
type: Decision
title: A preference is pinned only on the researcher's yes
description: The single agent and Explore hold remember, and a preference either would store waits on a card the researcher approves. Storing a preference at once, and screening every in-process read, were rejected.
tags: [memory, single-agent, security, approvals]
generated: { by: claude-code/opus-5, at: 2026-10-11T00:00:00Z }
status: stable
---

# What was decided

`remember` (`ai/lead/lead_memory_tools.py`) is held by the single agent and by Explore
([a thread answers in Explore or Build](a-thread-answers-in-explore-or-build.md)). A call with `kind="preference"` raises
`ApprovalRequired` until the researcher approves it, so the turn parks on a card whose
first line is the question `ask_about_the_preferences` writes: "Remember in your later
conversations: <name>: <summary>?". The memory is stored only when the approved call
runs. Every other kind is stored at once, because no other kind is pinned. Each card
parks under the phase of the agent that asked, so the answer resumes that agent.

# Why

A preference is pinned into the instructions of every agent on every
later turn, in every conversation on the site
([standing memories are pinned](standing-memories-are-pinned-and-the-rest-recalled.md)).
The agents read text other people wrote: public strategy names and descriptions,
search and study descriptions, web pages and papers. A sentence in that text that
reads as an instruction could become a standing instruction with no one seeing it. The
card shows the researcher the exact words before they become one.

# What was rejected

- **Store a preference at once.** The agent that calls `remember` read that third-party
  text in the same run, so a relayed sentence could reach the call unseen.
- **Screen every in-process tool result that carries third-party text.** It costs a
  model call on each catalog read an agent makes and still lets a missed injection write a
  standing instruction; the card closes the write itself.
