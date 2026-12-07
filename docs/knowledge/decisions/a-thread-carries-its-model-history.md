---
type: Decision
title: A thread carries its model history, compacted by its model's size
description: Explore and the single agent start every turn from the thread's own model messages, and a run compacts them only when they pass a target the model catalog sets below the model's long-prompt price tier; old tool results are cleared first, except the reference reads, then the run's model summarizes, then the oldest messages are dropped. A stopped turn keeps what settled, existing threads start blank, a copy carries the history, and a past call to a tool the request does not offer goes as text. Elision by call count, the last six exchanges as pinned text, provider compaction and a Strategist-only patch were rejected.
tags: [agents, context, history, compaction, cost]
generated: { by: claude-code/opus-5.5, at: 2026-12-07T00:00:00Z }
status: stable
---

# What was decided

**One history per thread.** Explore and the single agent of a Build turn start a new turn from
the thread's own pydantic-ai messages, `TurnState.thread_messages_json` in the checkpoint, read
by `assistant_core.graph.thread_history.thread_history` (`ai/graph/_explore_turn.py`). Both
agents read and write the same history. A clicked row, a card answer and a durable task's
completion enter it as the messages their runs produce; a parked card still resumes through
`resume_history`. A turn that parks a card or a task stores its settled part and its prompt,
so a message typed over the card reads that turn. A resumed run's messages, from the response
that made the parked call, are appended to the history the thread holds when it settles
(`assistant_core.graph.thread_history.advanced_history`, through
`ai/graph/_explore_run.py::ExploreRun.history_delta`), so a turn that ran while a task worked
stays in it and every call stays beside its result; after that turn's answer, the user message
"The task from an earlier message finished." comes before the resumed call. The pinned section of the last exchanges (`pinned_conversation`) is gone;
`domain/exchanges.py` stays as the input of the turn router and the message reader only.
`pinned_user_prompt` stays, because compaction keeps the first user message of the history and
not the latest one.

**Compaction by size.** Every run of either agent carries
`assistant_core.conversation.history.context_compaction` (`ai/graph/explore_node.py`), which is
pydantic-ai-harness `TieredCompaction` over three tiers, cheapest first, until the history fits
its target:

1. `ClearToolResults` replaces old tool results with `CLEARED_RESULT`, except the results of
   `REFERENCE_READS`, and makes no model call;
2. `SummarizingCompaction` asks the run's own model to summarize the older messages and keeps a
   recent tail of a quarter of the target;
3. `SlidingWindowCompaction` drops the oldest messages when the summary failed or the history is
   still over.

The tiers run only when the history passes the target, so the requests between two compactions
extend each other and keep the provider's prompt cache. The history the run stores is the
compacted history, the one the model last saw; the event log keeps every part for display.

**The target per model.** `ModelEntry.compaction_target` (`platform/model_entry.py`, read through
`platform/model_catalog.py::compaction_target`) is the smallest of `COMPACTION_CEILING`
(400,000), `TIER_SHARE` (0.9) of the long-prompt tier's `above_tokens`, and 0.9 of the context
size: 244,800 on the OpenAI models (tier 272,000), 90,000 on Claude Haiku 5.5 (tier 100,000),
400,000 on Claude Sonnet 5.5. A model the catalog does not list compacts at the ceiling.

**Reference reads are declared.** A tool declaration marks a reference with
`ToolDeclaration.reference` (`ai/agents/tool_effect.py`), which only a read may carry;
`ai/agents/tool_declarations.py::REFERENCE_READS` collects them: `get_search_overview`,
`get_parameter_options` and `list_record_columns`. Their results are never cleared by the first
tier. When they alone keep the history over the target, the summary tier summarizes them with the
rest.

**A stopped turn keeps what settled.** `RunMessagesTap` (assistant-core) holds the run's messages
after each request. A run that ends at the call limit or at a spent allowance stores its history
up to the last settled exchange, its own prompt when nothing settled, and its stop reply after
them (`ai/graph/_explore_run.py::ExploreRun.history_delta`). A cancelled turn stores the same
through `assistant_core.graph.thread_history.keep_the_stopped_history`
(`ai/conversation/turn_runner.py`); when the cancel undid strategy writes, the fixed
`STOPPED_TURN_NOTE` (`ai/conversation/turn_stop.py`) follows, so the history does not show
writes the site no longer holds. A turn stopped before any node wrote its history keeps its
own prompt before the note. A run that failed keeps none, since its reply asks for the
message again.

**A past call to a tool the request does not offer goes as text.** `ForeignCallsAsText`
(assistant-core) renders each such call and its result as text before every request, on every
provider; the stored history keeps the call form. This happens on a turn that follows one by the
other agent.

**Existing threads start blank.** A thread whose checkpoint holds no model history starts its
next turn with none. Its stored exchanges are not converted.

**A copy carries everything.** A viewer's copy and a branch carry the full model history,
account reads included, as a share shows the thread as its owner saw it
([a share shows the thread as its owner saw it](a-share-shows-the-thread-as-its-owner-saw-it.md)).
The share dialog's copy box says that the copy's assistant reads what the conversation read.

# Why

An Explore turn on PlasmoDB QA ran 41 model steps and 92 tool calls on `openai:gpt-6-luna`, 1.31M
tokens, wrote no text, and ended at the call limit. From step 11 to step 38 it made about one
`get_parameter_options` call per step, re-checking values the search overviews it read at step 2
already listed in full. The runtime's elision (`elide_consumed`) kept the last three tool results
whole and cut every older result over 400 characters to its first 220, by call count: the model
lost the schemas while the context was about 30,000 tokens of a 1.05M window.

A new turn started with no model history, and only the last six exchanges' text carried over. A
follow-up about anything a tool read ("the second paper", "that search's parameters") had
nothing to point at, and a stopped run saved nothing, so "continue" started again from the
beginning.

The target sits under the price tier because a request over the tier is priced at the
long-prompt rates, which a researcher on their own key pays.

# What was rejected

- **Elision by call count.** It cut what the model was still working from at any context size,
  and the model fetched it again.
- **The last six exchanges as pinned text**
  ([the Lead reads the conversation's last exchanges](the-lead-reads-the-conversations-last-exchanges.md)).
  Its reason, a multi-agent pipeline whose history grew without bound, is gone with the pipeline,
  and compaction now bounds the history.
- **Provider compaction first, ours as the fallback.** It summarizes everything before the
  current step with no way to keep a result whole, OpenAI's result is encrypted, the behavior
  differs by provider, and CI could test only the fallback.
- **A Strategist-only patch** (larger elision limits, a findings note per turn). It is not the
  real history, and it is a second mechanism beside the runtime's.
- **Converting the stored exchanges of existing threads.** A second path for threads that a new
  turn can start without.
- **Sending a foreign past call as a call.** Whether a provider accepts a history that names an
  undeclared tool is not documented, and pydantic-ai notes that some providers refuse it. A live
  check per provider is open
  ([backlog](../backlog/check-foreign-tool-calls-per-provider.md)).
- **Dropping `pinned_user_prompt`.** Both harness tiers keep the first user message; making
  them keep the latest one is more code than the few hundred tokens the pin costs.

# Known effects

The offered tool set is read on every request. A tool whose offer depends on a read can leave
and return within one turn: `write_phyletic_expression` is offered on an error of
`ai/tools/standalone/orthomcl_expressions.py::offered_where_the_taxonomy_is`, and
`read_gene_record` is hidden where `ai/tools/standalone/gene_record.py::genes_are_held` finds no
gene record class. A past call to such a tool then flips between
call form and text form, which breaks the prompt cache prefix once.

# What the reader can check

`tests/unit/platform/test_compaction_target.py`, `tests/unit/ai/agents/test_reference_reads.py`,
`tests/unit/ai/graph/test_an_overview_outlives_a_long_turn.py`,
`tests/unit/ai/graph/test_a_thread_carries_its_history.py`,
`tests/unit/scripted/models/test_the_mock_runs_the_real_compaction.py`, and the integration tests
`test_a_stopped_turn_keeps_its_history.py` and `test_a_copy_carries_the_history.py`.
