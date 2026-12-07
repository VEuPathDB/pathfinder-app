---
type: Decision
title: A phyletic expression travels by handle
description: write_phyletic_expression returns an `expr:` handle and keeps the expression in the thread's checkpointed domain state; every tool that reads stated values reads the expression a handle names, from what the thread wrote or what its strategy holds. Returning the text for the model to copy, and keeping the handle on a per-call copy of the agent state, were rejected.
tags: [orthomcl, phyletic, single-agent, state]
generated: { by: claude-code/opus-5.5, at: 2026-12-05T00:00:00Z }
status: stable
---

# What was decided

`write_phyletic_expression` (`ai/tools/standalone/orthomcl_expressions.py`) returns
`handle`, the `expr:` digest of the expression (`domain/strategy/expression_handles.py::expression_handle`),
in place of the expression. The expression is kept under its handle in
`StrategyDomainState.written_expressions`, which the checkpoint holds, so a turn that parked
on a card or a task and resumed reads it. At the turn end (`ai/graph/expression_store.py::held_by_handle`)
an expression is kept only while an open question, an offered reading, a separation offer, a
follow-up row or a parked call names its handle; an expression the strategy holds is read
again from its steps, so the store does not grow with the thread. A later turn that names a
dropped handle is refused and writes the pattern again.

The stated values of every tool are read in one place, `stated_typing.resolved_stated`, which
`typed_values`, `typed_context_read` and the asked values of `check_strategy` call, under a `StatedContext` (`expression_handles.py`), the resolve context
plus the expressions a handle can name: those the thread wrote and those the strategy's steps
hold, which is the handle a strategy read shows. A `phyletic_expression` value that is a handle
is read as its expression before the site reads it; a handle neither source holds is refused
with the problem named. `build_strategy`, `apply_operations`, `update_leaf_params`,
`replace_subtree`, `count_search` and an applied row all read values there.

`agent_deps_for` gives each call's agent state the domain's own `written_expressions` and
`computed_comparisons`, not copies, so what a call stores is the thread's.

# Why

The text of an expression for a comparison over many protein counts runs to thousands of
characters. The model copied it into each build call, and the compaction that keeps the
context small can clear an earlier tool return or fold it into a summary, which leaves nothing
whole to copy. A handle is twelve hex digits, and the expression it names does not depend on
the model's context.

# What was rejected

**The text, for the model to copy.** The copy costs output tokens on every call, and the
copy is lost when compaction clears the return it came from.

**The handle on the agent state of the call.** Each call's agent state was a copy of the
domain, so a handle written by one call was gone in the next; that was the reason the
handle was rejected before ([a build turn runs one agent](a-build-turn-runs-one-agent-on-single-threads.md)).
