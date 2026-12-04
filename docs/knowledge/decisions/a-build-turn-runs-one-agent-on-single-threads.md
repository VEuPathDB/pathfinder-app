---
type: Decision
title: A build turn runs one agent on single threads
description: On a thread created with the single build agent, a Build turn runs one agent (`ai/single/`) that holds Explore's reads, the counts, the write tools, gene sets and controls, the lent catalog reads, the rows and the strategy check, with no operational spec, no sub-agents and no FRAME card. It asks before a write that replaces the whole strategy and before a sweep, parks its cards under its own phase, and writes a phyletic expression as text. The Lead's spec checks on these writes, separate_controls, create_eda_step and ask_eda_cut on this agent, and a handle for the phyletic expression were rejected.
tags: [agents, single-agent, approvals, graph, rows]
generated: { by: claude-code/opus-5.5, at: 2026-12-04T00:00:00Z }
status: stable
---

# What was decided

**The node.** The graph holds a `single` node beside `lead` and `explore`. It is the Explore
node's runner (`ai/graph/explore_node.py::make_explore_node`) handed another agent
(`ai/single/agent.py::build_single_agent`) and another parked phase (`domain/modes.py::SINGLE_PHASE`).
A card or a durable call it parks carries phase `single`, and `route_of_parked_phase` reads
every phase other than Explore's as Build, so the route node sends the resume back to the
`single` node of a `single` thread with no second routing rule. The route node reads the
message's flags (`read_the_flags`) beside every Build turn of a `single` thread, Auto included,
so the off-topic pin holds there; it never starts the Lead's full reader for one.

**The tools.** `ai/single/tools.py::build_single_toolset` holds Explore's catalog and account
reads, memory, the counts, `build_strategy`, `apply_operations`, `update_leaf_params`,
`update_combine_operator`, `delete_step`, `replace_subtree` and `get_strategy`, the gene set
and control tools, `lookup_phyletic_codes`, `list_transforms`, `lookup_gene_records`,
`get_ai_expression_summary`, `write_phyletic_expression`, `suggest_next_steps` and
`check_strategy`. The agent adds the EDA tools Explore holds, `optimize_search_parameters` and
the research source. Every write runs through `inner_context` with an operational spec that
states only the goal, so no spec check refuses a write the researcher asked for.

**The approvals.** `build_strategy` over a strategy that exists and `replace_subtree` at the
root ask first: the call raises `ApprovalRequired`, and a `data-tool-summary` part asks
"Replace the current strategy (N steps, M genes) with a new one?". A first build, a delete and
a replace of one step run at once. `optimize_search_parameters` and `ask_to_read_the_account`
ask as they do for Explore. A delete the graph cannot place names `build_strategy`
(`DeleteSurface.SINGLE`), the way out this agent holds.

**The phyletic expression.** `write_phyletic_expression` returns the expression's text.
`build_phyletic_expression` returns a handle held on the pass's agent state; `inner_context`
copies that state for each call, so a handle built in one call is gone in the next.

# Why

A spike measured one agent against the pipeline at the same score for less than half the
cost. The pipeline's checks read the operational spec FRAME writes; this agent writes none, so
those checks would refuse writes the researcher asked for.

# What was rejected

**The Lead's spec checks on these writes.** They compare a write with criteria FRAME stated;
with no FRAME pass they compare it with nothing the researcher said.

**`separate_controls`, `create_eda_step` and `ask_eda_cut`.** The first ends on
`adopt_separating_strategy`, which builds through the Lead's spec. The export places its step
by the spec's structure and points at `edit_strategy`, and the cut card asks through
`consult_user`. None of these is a tool this agent holds.

**A handle for the expression.** Each call's state is a copy, so the handle is not there for
the write that binds it.
