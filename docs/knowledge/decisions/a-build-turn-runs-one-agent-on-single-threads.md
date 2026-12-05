---
type: Decision
title: A build turn runs one agent
description: A Build turn runs one agent (`ai/single/`) that holds Explore's reads, the counts, the write tools, gene sets and controls, the lent catalog reads, the rows and the strategy check, with no operational spec, no sub-agents and no FRAME card. It asks before a write that replaces or empties the whole strategy (the asked revision rides the checkpoint, so a moved strategy asks again) and before a sweep, parks its cards under its own phase, undoes through the Lead's undo target, and writes a phyletic expression as text. The Lead's spec checks on these writes, a second approval path for the measured strategy, and a handle for the phyletic expression were rejected.
tags: [agents, single-agent, approvals, graph, rows]
generated: { by: claude-code/opus-5.5, at: 2026-12-04T00:00:00Z }
status: superseded
---

> Superseded by [the single agent is the only Build agent](the-single-agent-is-the-only-build-agent.md): every Build turn runs the single agent, and no thread keeps a build agent of its own.

# What was decided

**The node.** The graph holds a `single` node beside `explore`. It is the Explore
node's runner (`ai/graph/explore_node.py::make_explore_node`) handed another agent
(`ai/single/agent.py::build_single_agent`) and another parked phase (`domain/modes.py::SINGLE_PHASE`).
A card or a durable call it parks carries phase `single`, and `route_of_parked_phase` reads
every phase other than Explore's as Build, so the route node sends the resume back to the
`single` node of a `single` thread with no second routing rule. The route node reads the
message's flags (`read_the_flags`) beside every Build turn of a `single` thread, Auto included,
so the off-topic pin holds there; it never starts the Lead's full reader for one.

**The tools.** `ai/single/tools.py::build_single_toolset` holds Explore's catalog and account
reads, memory, the counts, `build_strategy`, `apply_operations`, `update_leaf_params`,
`update_combine_operator`, `update_step_metadata`, `add_step_filter`, `delete_step`,
`clear_strategy`, `replace_subtree` and `get_strategy`, the gene set and control tools,
`compare_search_variants`, `run_control_tests_on_step` (durable and sequential, as VERIFY
registers it, read under `verification_scope` and parked under phase `single`),
`lookup_phyletic_codes`, `list_transforms`, `lookup_gene_records`,
`get_ai_expression_summary`, `write_phyletic_expression`, `suggest_next_steps`,
`check_strategy`, `undo_last_change`, `insert_saved_strategy`, `separate_controls`,
`adopt_separating_strategy` and `consult_user`. The agent adds the EDA tools, `ask_eda_cut`
included, with `create_eda_step` bound to `export_the_analysis`, which places the study step
through `apply_operations` and names no spec; `optimize_search_parameters`; and the research
source. `undo_last_change` and the Lead's undo read one target
(`services/strategies/revision_ops.py::undo_target`, through
`ai/lead/undo_target.py::strategy_to_undo_to`). `adopt_separating_strategy` mints the offer's
tree with the Lead's `mint` and writes it with `build_strategy`'s `write_tree`. Every write runs through `inner_context` with an operational spec that
states only the goal, so no spec check refuses a write the researcher asked for.

**The approvals.** `build_strategy` over a strategy that exists and `replace_subtree` at the
root ask first, and so do `insert_saved_strategy` with no target step and
`adopt_separating_strategy` over a strategy that exists, through one check
(`ai/single/replacing.py::ask_before_replacing`): the call raises `ApprovalRequired`, and a
`data-tool-summary` part asks "Replace the current strategy (N steps, M genes) with a new
one?". `clear_strategy`, which runs the Lead's clear (`ai/lead/lead_tools.py::clear_the_strategy`),
and a `delete_step` whose cascade takes every step (`ai/lead/delete_rules.py::leaves_no_step`,
read from the graph) ask through the same check, "Clear the current strategy (N steps, M
genes)?". The question keeps the strategy revision it asked about on
`StrategyDomainState.replacements_asked`, keyed by the call; a yes writes only when the
strategy still holds that revision, and otherwise asks again; a no drops the revision, and
so does a copy of the thread for another account. The web shows the latest question the call
wrote while it waits (`content/parts/callRecords.ts::askedLine`), for the generic approval card
and for the separation card alike, and a separation card whose adopt ran unasked says it was
built at once. `consult_user` registers with the Lead's `consult_can_ask` (`consult_tool`),
`separate_controls` with the Lead's options (`separation_tool`), and asks for a real blocker
only. A first build, and a delete or a replace of one step that leaves a step standing, run
at once.

**The rows.** `suggest_next_steps` takes up to two changes and one or two questions
(`Field(max_length=2)` on its `changes`, `Field(min_length=1, max_length=2)` on its
`questions`), so another count returns to the model as a validation retry. The changes, the
finish row and the questions together make at most four rows (`ROWS_AT_MOST`, the validator on
`domain/follow_ups.py::RowOffer`), and a breach is a retry naming the bound. A question is
stored as an `ask` row with no count, after the changes, and a click on it opens an Explore
answer. With no strategy a change row is refused, since a change needs a step to change, and
the turn offers questions only. Every turn that is not off topic ends its reply only once it
has offered rows (`TurnMarkers.owes_rows`, from `rows_offered`): the output validator
`ai/single/agent.py::end_on_rows` sends a reply with none back to the model. A parked card
needs none. A turn with no strategy owes its questions too: a researcher who got no strategy
still gets a next question to ask.

**The undo.** `undo_last_change` rebuilds the whole stored tree through `write_tree` and asks
nothing. The researcher asked for the undo, so a question would ask them twice. This agent
holds no spec to diff against the stored revision, so it cannot push only the difference the
Lead pushes; a rebuild may mint WDK steps again that the change did not touch, and the restored
strategy is still the stored revision. `optimize_search_parameters` and `ask_to_read_the_account`
ask as they do for Explore. A delete the graph cannot place names `clear_strategy`
(`DeleteSurface.SINGLE`), the way out this agent holds.

**The phyletic expression.** `write_phyletic_expression` returns the expression's text.
`build_phyletic_expression` returns a handle held on the pass's agent state; `inner_context`
copies that state for each call, so a handle built in one call is gone in the next.

# Why

A spike measured one agent against the pipeline at the same score for less than half the
cost. The pipeline's checks read the operational spec FRAME writes; this agent writes none, so
those checks would refuse writes the researcher asked for. Every tool the Lead and the build
pass hold has a tool here except the ones this design replaces (spec section 3, "Lead,
FRAME, BUILD and VERIFY become one agent with tools", and section 4.4): the phase dispatch
(`frame_problem`, `edit_strategy`, `recover_failed_steps`, `verify_strategy`), the ledger
read, the Lead's `propose_changes` card, which the rows replace, and the build pass's
scratch (`think`, the notes and `request_search_inspection`, whose catalog read
`get_search_overview` gives here). `tests/unit/ai/test_the_single_agent_holds_the_lead_s_tools.py`
pins that list. VERIFY's own reads of samples, sizes and downloads are not on it. `LeadDeps`
refuses a single thread that holds a spec.

# What was rejected

**The Lead's spec checks on these writes.** They compare a write with criteria FRAME stated;
with no FRAME pass they compare it with nothing the researcher said.

**A second approval path for the measured strategy.** The Lead's adopt card is its own
approval; on this agent the adopt asks through the same replacement check as every other
whole-strategy write, so a researcher meets one question.

**An undo that pushes only the difference.** It needs the stated spec of both revisions,
which this agent never writes.

**A handle for the expression.** Each call's state is a copy, so the handle is not there for
the write that binds it.
