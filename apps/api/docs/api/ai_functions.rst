AI Functions Reference
======================

Every function an agent can call, listed by the agent that carries it. A tool
is a plain async function on a pydantic-ai ``FunctionToolset``; the toolset an
agent is built with decides what that agent is allowed to do. There is no
global tool registry: widening an agent means editing its toolset module.

:doc:`tools` documents the same functions from their source. This page is the
index by caller.

Single Agent
------------

Built in :py:func:`strategist.ai.single.agent.build_single_agent` with
:py:func:`strategist.ai.single.tools.build_single_toolset`. It runs every
Build turn and ends on ``suggest_next_steps``.

**Catalog reads**

- ``get_record_types``, ``search_for_searches``, ``get_search_overview``,
  ``get_parameter_options``, ``list_transforms`` -- What the site can search
  and how.
- ``lookup_phyletic_codes`` / ``write_phyletic_expression`` -- Species and
  clade codes, and an ortholog pattern written from them.
- ``count_search``, ``genes_in_search`` -- Count or list a search before it is
  a step.

**Strategy writes**

- ``build_strategy`` -- Build a whole strategy from one tree. Asks first over
  an existing strategy.
- ``apply_operations`` -- Edit with a batch of operations.
- ``update_leaf_params``, ``update_combine_operator``,
  ``update_step_metadata``, ``add_step_filter``, ``rename_strategy`` -- One
  change to one step or to the strategy.
- ``delete_step``, ``replace_subtree``, ``insert_saved_strategy`` -- Remove or
  replace part of the tree. A write that empties or replaces the whole
  strategy asks first.
- ``clear_strategy`` -- Throw the strategy away. Asks first.
- ``undo_last_change`` -- Restore the revision before the last change.

**Results and checks**

- ``get_strategy``, ``get_live_strategy_state`` -- The strategy as it stands.
- ``list_record_columns``, ``step_columns``, ``count_by_column``,
  ``count_step_by_column``, ``read_search_table``, ``read_step_ids`` -- What a
  step returned.
- ``read_gene_record``, ``lookup_gene_records``, ``get_ai_expression_summary``,
  ``read_experiment`` -- One gene, or one experiment.
- ``check_strategy`` -- Compare the strategy with what the researcher asked.
- ``suggest_next_steps`` -- The two to four rows the turn ends on, with
  counts code measures.

**Controls and comparison**

- ``build_control_set``, ``list_control_sets``, ``read_control_set``,
  ``use_control_set`` -- Saved control genes.
- ``read_gene_ids_from_gene_set`` / ``read_gene_ids_from_strategy`` -- Gene IDs
  to use as controls.
- ``run_control_tests_on_step`` -- Control tests against a built step.
  Durable.
- ``optimize_search_parameters`` -- Optimize parameters against control gene
  lists. Durable, asks first.
- ``separate_controls`` / ``adopt_separating_strategy`` -- Measure a strategy
  that separates the controls, and build it on a yes. Durable, asks first.
- ``compare_search_variants`` / ``compare_variants_scored`` -- Run two or more
  search configs and compare or rank them.

**Gene sets and export**

- ``save_gene_set``, ``list_gene_sets``, ``read_gene_set``.
- ``export_result`` -- A CSV or TSV file of a step, through the site's own
  tabular report, or of a gene set's ids. Both agents carry it.

**The researcher's account**

- ``ask_to_read_the_account`` -- Ask leave to read the account. Asks first.
- ``read_my_strategies``, ``list_my_threads``, ``read_my_thread`` -- Read it
  once leave is given.

Explore Agent
-------------

Built in :py:func:`strategist.ai.explore.explore_agent.build_explore_agent`.
None of its tools writes the strategy. It carries the catalog reads, the
record and table reads, the account reads and the EDA reads above, plus:

- ``propose_readings`` -- Name and count whole plans the site can build.
- ``export_result`` -- A file of a step or of a gene set.
- ``consult_user`` -- Ask the researcher to pick between readings.

EDA
---

:py:func:`strategist.ai.tools.toolsets.eda.build_toolset`. Both agents carry
the reads; only the single agent exports a step.

- ``search_eda_studies`` -- Find a study by what it measures.
- ``describe_eda_study`` -- The study's entity tree and one entity's
  filterable variables.
- ``open_eda_analysis`` -- Open an analysis, so filters and computes have
  somewhere to live.
- ``set_eda_filters`` -- Set the whole subset of the open analysis.
- ``preview_eda_subset`` -- Count what the filters select on one entity.
- ``read_eda_statistics`` -- The service's statistics for a variable.
- ``run_eda_compute`` / ``run_eda_dimensionality_reduction`` -- Differential
  expression and PCA on the worker. Durable.
- ``ask_eda_cut`` -- Ask the researcher where to cut a ranked result.
- ``create_eda_step`` -- Export the analysis into the strategy as a WDK step.

Shared
------

Both agents carry these.

- ``search_memory`` -- Search the user's cross-thread memory semantically.
- ``remember`` -- Store an explicit memory for this user.
- ``research_web_search`` / ``research_literature_search`` -- Web and
  literature search, served by the research tool server.

Deferred Tools and Approvals
----------------------------

Two mechanics change how a call ends.

- **Approval.** ``consult_user``, ``clear_strategy``,
  ``optimize_search_parameters``, ``separate_controls``,
  ``adopt_separating_strategy`` and ``ask_to_read_the_account`` ask before
  they run, and ``remember`` asks when it would store a preference. A write
  that replaces the whole strategy asks through ``ask_before_replacing``. The
  SDK emits a ``tool-approval-request`` chunk and the turn waits for the
  user's answer.
- **Durable.** ``run_control_tests_on_step``, ``optimize_search_parameters``,
  ``run_eda_compute``, ``run_eda_dimensionality_reduction`` and
  ``separate_controls`` defer to the worker and answer on a new turn.
  Each is registered ``sequential=True``: one parked call is checkpointed per
  turn, so a batch that fired two of them would leave the second unanswered.
