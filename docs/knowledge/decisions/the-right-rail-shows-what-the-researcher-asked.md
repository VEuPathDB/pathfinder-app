---
type: Decision
title: The right rail shows what the researcher asked
description: The right rail holds Strategy, Review and a Study panel that appears with a study; Review states the question, whether each stated requirement is met, build problems, the spot check, the values chosen for the researcher and the caveats; six panels of pipeline state were rejected.
tags: [web, rail]
generated: { by: claude-code/opus-5.5, at: 2026-11-09T00:00:00Z }
status: superseded
---

> Superseded by [the single agent is the only Build agent](the-single-agent-is-the-only-build-agent.md): the ledger, the requirements and the evidence card the Review panel read are deleted; Review shows the strategy as built and whether it was checked.

# What was decided

The right side has three panels (`state/useRightRailStore.ts::RIGHT_RAIL_PANELS`): Strategy,
Review, and Study, whose button shows only while the thread has a study. Their buttons are a
pill at the top right of the conversation (`rail/RailToggle.tsx`), and on a phone they sit in
the bottom bar; help, settings and the Strategist mark sit at the foot of the left rail. A side
panel stays beside the conversation only while the conversation keeps 600 px
(`lib/layout/dock.ts::dockLayout`); otherwise the panel opened last floats over it as a drawer.
The nav rail and the sidebar count only on a page that draws them: the app shell states it with
`LeftSidebarDrawn` (`state/useDockLayout.ts`), and a shared page, which draws neither, gives the
conversation their width.
Spend is one ring beside Attach (`composer/SpendRing.tsx`): it fills to the share of the
account's monthly allowance spent, and its tooltip holds this conversation's total, the month's
spend against the allowance and the reset date. Review
(`features/conversation/rail/review/`) is one scroll: what runs now, the question, a verdict,
each requirement the researcher stated with its status, the steps that failed or returned
nothing, the sampled genes by fit, the values the assistant or the site chose with a button that
asks to change one, the caveats, the assistant's notes and the memories the thread recalled.
`reviewModel.ts` derives all of it from the ledger, the latest evidence card, the running phase
and the strategy; the components only draw it.

The ledger is read section by section (`review/readLedger.ts`). A section the current schema
refuses is absent, and an unreadable entry of a listed array is dropped, so one retired value no
longer blanks the panel. A stored panel id from the six-panel rail opens its successor.

The rail sets no text under 12px, no uppercase labels, and monospace only for record IDs
(`rail/railType.test.ts`).

# Why

The six panels showed the pipeline's state: flag and counter rows, search and parameter
names, a context-window bar, every memory of every thread. A researcher reading the rail wants
to know what was asked, what was built, whether it holds up and what still runs. The data for
each answer was already in the thread.

# Rejected

- **Keep the six panels and restyle them.** The content, not the styling, was the problem: a
  restyled `open slots 0` row still answers no question a researcher asks.
- **Move the full evidence card into the rail.** The card stays in the thread, beside the reply
  it supports; Review summarizes it.
- **A context-window figure.** Only the Lead's window was measured, while each sub-agent starts
  fresh, so the figure named a budget the researcher cannot act on. Spend is the budget they
  can act on.
- **A second spend meter in the left rail.** It drew the same ring as the composer's; one ring
  holds both the conversation and the month.
- **The panel buttons in the left rail.** The left rail moves between pages; the panels belong
  to the conversation in front of the researcher.
- **A fixed 900 px breakpoint.** Between 900 px and about 1,300 px two docked panels left the
  composer too narrow to use.
