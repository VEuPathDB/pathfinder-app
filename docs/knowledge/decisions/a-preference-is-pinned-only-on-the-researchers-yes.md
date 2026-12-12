---
type: Decision
title: A preference is pinned only on the researcher's yes
description: Superseded - remember now saves non-blockingly and emits an inline saved chip with one-click Undo and Settings link; blocking on an approval card for preferences was replaced.
tags: [memory, single-agent, security, approvals]
generated: { by: claude-code/opus-5, at: 2026-10-11T00:00:00Z }
status: superseded
---

# Superseded

`remember` (`ai/lead/lead_memory_tools.py`) now saves immediately without raising
`ApprovalRequired`, and emits `data-memory-saved` (`DataMemorySaved.tsx`) inline in
the conversation with the exact saved name/summary, a one-click **Undo** button
(which deletes the row via `DELETE /api/v1/memories/{key}`), and a link to
**Settings > Memory**. Blocking the turn with a modal approval card caused
unnecessary friction on every stated preference and conflicted with the
save-at-will experience researchers expect from frontier assistants.
`ask_about_the_preferences` has been removed, and `forget_memory` lets the
researcher remove any saved memory directly in chat.
