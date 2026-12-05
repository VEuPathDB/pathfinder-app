---
type: Decision
title: The single agent is the only Build agent
description: Every Build turn runs the single agent, and the multi-agent pipeline is deleted - the Lead, the FRAME, execution and verification sub-agents, the investigation ledger, the operational spec checks on the write tools, the thread's requirements, `propose_changes`, the evidence card and the `build_agent` setting with its column. Keeping the pipeline as a fallback behind the setting was rejected.
tags: [agents, single-agent, graph, architecture]
generated: { by: claude-code/opus-5.5, at: 2026-12-04T00:00:00Z }
status: stable
---

# What was decided

The turn graph is `route -> apply_row | explore | single -> finalize_turn`. The route node
sends every Build turn to the `single` node, and a card or a durable call parked under any
phase other than Explore's resumes there. A thread has no build agent of its own:
`conversation_modes` holds no `build_agent` column, `BUILD_AGENT` is gone from the settings,
and the eval runner stamps no arm. The column never reached a release, so no migration adds or
drops it. `conversation_analyses.subset_previewed`, which only the Lead's preview read, is
dropped by `2026_12_05_0001`.

The researcher's VDI uploads are no longer offered per turn. The single agent finds an
uploaded id list through `list_gene_sets`, which lists the uploaded lists on the site beside the
saved gene sets, each with the search, parameter and value that select it, so the agent builds
the step from that search.

What only the pipeline read is deleted with it: `ai/lead/lead_agent.py` and its node, the
sub-agent dispatch and tools, the FRAME, execution and verification roles and their
instructions, `InvestigationLedger`, `ThreadRequirements` and the requirement lifecycle,
`propose_changes` and its card, the evidence card, the spec checks inside the write tools
(`build_strategy_from_spec`, the refusal of a write the spec did not state, and the criteria
cleanup in `delete_step`), and the scripted mock's Lead, FRAME, BUILD and VERIFY arcs. The
web drops the part kinds only the Lead emitted (`data-sub-agent-call`, `data-sub-agent-step`,
`data-ledger-update`, `data-evidence-card`, `data-delete-cascade`), the rail's requirement
review, the trace's phase groups and the Settings rows for the removed roles; the `explore`
role is the one model a researcher picks, and the composer reads attachments with it.

The operational spec keeps only what an offered reading and a controls offer read: leaf and
combine nodes, bound criteria and the controls rationale. Its operator reads, open slots, the
other structure kinds, a search's rationale, the card options other than a tail or a class
pick, the build's node results and organism change, the orthology round-trip rule
(`WDK-MAP-009` is withdrawn), the long-expression reading and the save of a computed
comparison as a step had no reader left and are deleted.

What the pipeline did that a researcher sees and the single agent keeps is ported, not lost:
the strategy a turn found before a clicked row applies is recorded, so the facts show the
count a step held before; the case memory is written from the built strategy and the
`check_strategy` verdict; a picked reading or a build offer from Explore reaches the single
agent as the message it builds from. An adopted controls offer records the words of each
step it writes, a row's count marks a search that read slowly, and a Build turn on a stored
strategy that does not parse stops at the single node before the agent runs, as the Lead did.

Every Build turn checks the strategy, including one that wrote nothing. A reply on a turn that
did not call `check_strategy` since its last write is held until the same check runs in code
(`ai/single/check_strategy.py::check_before_the_reply`); the strategy judge reads the
researcher's messages against the strategy, or against no step when the site holds none, and
in the same call reads the held reply and marks each mismatch the reply states plainly, naming
the unmet part and why it was not built (`reply_states_it`). Only a mismatch against the request
(`Mismatch.against_the_request`: a missing criterion, a criterion not removed, another scope, a
value, an operator or a missing search) that the reply does not state
(`StrategyCheck.unstated_in_reply`) sends the reply back, once per turn through `correct_once`,
so a turn that only answered a question, or that said what it could not build, ends as it was
written. A stated mismatch still leaves the strategy unchecked, and the work line of a
`check_strategy` call that found it keeps its warning: the line says what the strategy lacks and
the reply says why. The judge marks, for each mismatch, whether the researcher's words it rests
on ask the strategy to find, drop or change a criterion (`asks_the_strategy_to_hold_it`); a
message that asks for an answer, a comparison or a file holds the strategy to nothing, so a
mismatch that rests on one is dropped (`JudgeVerdict.contradictions`).
An off-topic turn and a parked card are not checked. Both checks record the verdict the memory
and the stop record read (`TurnMarkers.strategy_checked`) in one place,
`check_strategy.py::strategy_check`: a strategy with a step and no mismatch is checked.

# What researchers lose

The facts part no longer lists each step's parameters with who set each value, the searches
a step was chosen over, the requirements the turn could not state and the ones withdrawn,
or a stopped or failed check. These rows were written from the operational spec and the
ledger, which the single agent does not keep. The rail's review no longer lists the
requirements and the sampled-gene spot check; it shows the strategy as built and not yet
checked. A computed comparison is shown as its statistic and can no longer be saved as a
group list step, and a round trip through orthology that drops the INTERSECT is no longer
refused. A thread the pipeline answered still opens, but its sub-agent, ledger, evidence and
cascade parts are kinds the web no longer knows.

# Why

The owner chose the single agent for Build after a spike scored it at the pipeline's level
for less than half the cost. A fallback keeps two write paths and two sets of checks alive,
and every rule then has two homes. The head-to-head that follows compares this branch with
the pipeline on main, so no arm is needed inside one deployment.

# Rejected

- **Keep the pipeline behind `BUILD_AGENT`.** Two Build agents double every change to the
  write tools and the facts, and the setting would be read on every turn of every thread to
  pick a path that is never taken.
- **Keep the spec checks in the write tools for a later agent.** They refuse writes the
  researcher asked for when no spec states them; the rules they held now live in the tools
  they protect.

# The last commit with the pipeline

Commit `30c42c108` on `main` (release `v0.9.1-a29`) is the last one that holds the pipeline.
Restoring it means reverting to that commit, not reading this branch's history.
