# Log

## 2026-12-25

* **Implemented the four pure-push optimization and genomics pillars (answer cache, static tool prefixes, sandbox workbench, and JBrowse locus/track tools).**
  Added build-keyed Postgres caching (`wdk_answer_cache` table + `services/wdk_answer_cache.py`) and parallelized `probe_search_answer` reads; removed state-mutating `prepare=` predicates and `pinned_conditional_tools` so tool schemas stay static within a site (trimming registered tool schemas from 79,407 to 73,746 chars and eliminating 15-tool mid-turn churn; decision `tool-definitions-stay-static-within-a-site`); added zero-WDK/column draft staging (`read_records(draft_handle=..., to_sandbox=True)`), `commit_gene_list` via public `counted_id_list`, cross-turn `staged_tables` metadata, and build-keyed standalone TSV caching; and added read-only `read_genomic_locus` and `survey_genomic_tracks` tools backed by public `veupathdb.jbrowse` readers (`BigWigReader`, `TabixReader`, `GenomeReader`).
* **Deleted dead Explore reading-plan pipeline, removed wasted `conversation_modes` DB queries, and renamed internal `explore_*` graph modules/symbols to `single_*`.**
  Removed `services/experiment/reading_count.py`, `domain/strategy/reading_plan.py`, `ai/tools/standalone/analysis_offer.py`, `domain/strategy/ranking.py` (inlining `Weight` into `operational_spec.py`), `services/conversations/thread_mode.py`, `persistence/repositories/conversation_mode.py`, and `strategist_scripted/models/prose_arcs.py`. Dropped `pinned_picked_reading`, `offered_readings`, `proposed_readings`, `picked_reading`, `criterion_settings`, dead `Check.PROPOSAL_*` members, and `KeptThreadMode` while keeping `ConversationMode` ORM, OpenAPI `mode`/`FollowUpRow`, `AnalysisCut`/`Criterion.analysis_cut`, `EXPLORE_ROLE`, and `EXPLORE_PHASE` for persisted/wire compatibility. Renamed `explore_node.py`/`_explore_{run,stream,turn}.py` and their symbols (`SingleNode`, `SingleRun`, `SingleTurn`, `SingleAgent`, `StreamReplyGate`, `resolve_single_model_context`, `single-reply-*`) to `single_*`, and changed the fallback stage label from `"Exploring"` to `"Assistant"`.
* **Removed legacy pre-turn off-topic classifier and post-reply reply hold; restored 60fps smooth reveal.**
  Deleted `ai/graph/off_topic.py`, `ai/lead/message_reader.py`, `ai/prompts/`, `ai/lead/turn_contract.py`, `strategist_scripted/models/reading.py`, `check_before_the_reply`, `hold_the_redirect_short`, and `ExploreReplyGate.held`. Moved the two-sentence scope redirect into `SINGLE_INSTRUCTIONS`, kept the explicit `check_strategy` tool, `ReplyStream`, and `CardHold`, kept `TurnFacts.unchecked` for wire compatibility while removing `UNCHECKED_PROSE`, and updated `MarkdownTextPrimitive` to `smooth={{ minCommitMs: 16 }}` while keeping `useChat` `throttle: 50`.

## 2026-12-10

* **Decision recorded: single agent with AnswerService draft probing (`one-agent-probes-before-it-builds`).**
  Documented the retirement of the Explore/Build split and `gpt-6-luna` Decisions router in favor of a single agent graph (`route -> apply_row | single -> finalize_turn`) with persisted DB/checkpoint compatibility, the `probe_search -> combine_drafts -> inspect_draft -> commit_strategy` draft-probing workflow using stateless `AnswerService` reports, deterministic sanity flags (`empty_result`, `no_op_filter`, `disjoint_organisms`, `multi_organism_spread`, `near_whole_genome`, `read_cap_exceeded`, `count_drift`) and post-commit count reconciliation, tool consolidation on `single`, and retiring `ReviewPanel` and `ModeSwitch`/`ExploreMark` for a Strategy-default right rail with live `data-draft-snapshot` state. Marked [a thread answers in Explore or Build](decisions/a-thread-answers-in-explore-or-build.md) as `superseded` and logged the follow-up backlog item [move draft combines onto WDK stateless combine answer endpoints](backlog/wdk-stateless-combine-answer-endpoint.md).

## 2026-12-09

* **Single-agent E2E recordings verified (77/77 replay) and CI E2E enabled.**
  Recorded the 7 updated/new `feature/` specs against QA via `cedar`, verified the follow-up row click round-trip in `single-agent-surfaces.spec.ts` and the live QA Explore-to-Build EDA comparison handoff (`DS_66f9e70b8a`, `GenesByRNASeqpfal3D7_Su_seven_stages_rnaSeq_RSRCDESeq`), passed all 77 E2E tests in offline replay, and enabled `E2E_ENABLED=true`, closing `the-e2e-specs-follow-the-single-agent`, `the-row-click-and-uat-n1-are-verified-on-qa`, and `the-e2e-tier-runs-on-replayed-recordings`.
* **Dev-site benchmark harness, gold gene-set grading, and private split repo.**
  Added personal dev-site benchmark support (`muharram.yml` in the private benchmark repo), build-keyed gold gene-set materialization (`GoldCache`, `evals derive-golds`), Jaccard gene-set overlap grading and deterministic reply checks (`evals/geneset.py`, `evals/reply_checks.py`), paired cluster-bootstrap comparison (`evals/stats.py`, `evals compare`), offline corpus auditing (`evals/triage.py`, `evals triage`), WDK strategy sweep cleanup (`--sweep-wdk`), baseline policies (`--baseline`), multi-seed/concurrency/aggregate-only flags on `evals run`, and initialized private `VEuPathDB/ai-strategy-benchmark` for `judge` and `heldout` splits.
* **UAT flow checklists aligned with single-agent UI.**
  Updated `docs/knowledge/uat/` (`exit-criteria.md`, `index.md`, and `flows-*.md`) to reference `Summary` (`data-facts`), `work-line`, follow-up rows, and `check_strategy` in place of deleted pipeline cards and stage groups while keeping all eval corpus heading anchors intact, closing `the-uat-flows-follow-the-single-agent`.
* **Google models carry explicit catalog price meters.**
  Added `CatalogMeter` rates to all five Google cloud entries in `platform/model_catalog.py` (`3.00`, `1.50`, `4.00`, `0.75`, `0.30` per MTok) and replaced the snapshot-fallback test with `test_every_cloud_entry_carries_a_catalog_meter`, closing `every-model-has-a-catalog-price`.
* **Lean single-agent E2E suite replaces pipeline UAT and journey specs.**
  Retired the 14 pipeline-era `apps/web/e2e/uat/` and 4 `apps/web/e2e/journey/` specs (along with 38 removed mock arcs and 42 dead testids), aligned `e2e/fixtures/arcs.ts` 1-to-1 with the 13 active arcs in `strategist_scripted`, added `e2e/feature/single-agent-surfaces.spec.ts`, rewired the remaining 6 `feature/` turn specs, and tightened offline replay fail-fast budgets and `--no-build` support.
* **Gemini 4 lineup wired (Neon, Hydrogen, Carbon) and Argon retired.**
  Replaced `google:gemini-4-argon` with `google:gemini-4-neon` (flagship, deployment-paid, `3.00 / 0.15 / 15.00`), `google:gemini-4-hydrogen` (unranked, deployment-paid, `1.50 / 0.075 / 7.50`), and `google:gemini-4-carbon` (unranked, BYOK-only, `4.00 / 0.20 / 20.00`), and set `EXPLORE_MODELS["google"]["quality"]` to `google:gemini-4-neon`.
* **Gemini 4 Argon catalog price updated and stale backlog/ADRs pruned.**
  Updated `google:gemini-4-argon` in `platform/model_catalog.py` to `4.00 / 0.20 / 20.00` per MTok (matching `genai-prices`) and bumped `PRICES_AS_OF` to `2026-12-09`, closing `gemini-4-argons-price-changes-on-2026-12-01`. Pruned 56 unreferenced superseded decision files, trimmed pre-`2026-11-15` log entries to git history, and updated `README.md` to the single-agent and Explore architecture.

## 2026-12-07

* **Explore offers the open analysis as a plan.** `propose_readings` takes an `analysis_cut`
  (the open analysis's subset, or a volcano cut), mints its step through the function
  `create_eda_step` uses, counts it and offers it as a build row; the picked plan names the
  exact `create_eda_step` call, and the row is minted again on its click and refused when the
  genes it would select changed (`EdaStepPlan.gene_digest`), the analysis cannot be read or the
  site did not answer. A stated search that reads an analysis document is refused on every
  count path (`refuse_an_analysis_search`), and a commit refuses such a document unless the
  strategy held it or an export wrote it (`refuse_an_unwritten_document`), compared parsed. A
  variant is judged by `validate_parameters` as a step is, and counted on the values it
  returns. A cut that keeps no gene writes no step.
* **A comparison figure states both sides.** The viz part carries the retained ids of each side
  (`EdaRetainedSides`, from `services/eda/compute.py::retained_sides`), the figure and the tab
  state the count per group and list each side's ids, and the compute's guidance says the
  figure lists them. A volcano part stored before this shows the stale-part notice.
* **A study a turn read is a record a reply links.** Describing or opening a study records its
  dataset page on a site that publishes it (`services/eda/study_site.py::dataset_page_url`); a
  researcher's own upload has no page.
* **The golden chat stream carries the lead usage of each request.** The fixture was recorded
  before the conversation's spend rose live.

* **The summary under a reply starts folded.** `TurnSummary` opens on its toggle; no
  numbered exhibit sits in it, so no exhibit link needs it open.

* **A question row names a record as the researcher types it.** `Question`
  (`domain/follow_ups.py`) turns a `[record:<id>]` reference into the bare id
  (`domain/reply_note.py::as_typed`), since a row is sent as the researcher's own message and
  only a reply links a reference.

* **The conversation's spend rises live.** Every charge of the turn's meter also sends the
  run's `data-lead-usage`, which the ring's `This conversation` row sums, so it rises after each
  model request and a stopped turn keeps what it spent; the part was sent once, at the node's end.

* **A thread carries its model history.** Explore and the single agent start every turn from
  the thread's own model messages (`TurnState.thread_messages_json`), and the pinned section of
  the last exchanges (`pinned_conversation`) is deleted; `pinned_user_prompt` stays, since
  compaction keeps the first user message and not the latest. The runtime's elision is replaced
  by `context_compaction` (assistant-core, pydantic-ai-harness `TieredCompaction`): old tool
  results cleared except `REFERENCE_READS`, then a summary by the run's model, then a sliding
  window, only past the target `ModelEntry.compaction_target` sets (0.9 of a long-prompt tier
  or of the window, at most 400,000). A stopped turn keeps its settled history and its own
  prompt; a cancel that undid writes adds `STOPPED_TURN_NOTE`, and a limit or allowance stop
  adds its reply. A parked turn stores its settled part and prompt, and a resumed run is
  appended to the history the thread holds then (`advanced_history`). A past call to a tool the request does not offer goes as text
  (`ForeignCallsAsText`). A repeated read always carries its first answer. Spend is charged
  per model request with a live `data-turn-usage`, and the allowance is read before every
  request the deployment pays for: the agents, the notes compaction and the title; the reset
  date shows in UTC. The scripted model reports measured input usage and answers summary
  requests, so the mock runs the real compaction. A copy carries the history, and the share
  dialog's copy box says so. Existing threads start blank. A live check per provider of a past
  call to an undeclared tool is on the backlog
  ([a thread carries its model history](decisions/a-thread-carries-its-model-history.md),
  [check foreign tool calls per provider](backlog/check-foreign-tool-calls-per-provider.md)).

* **A turn near its limit answers.** The 600000-token turn budget (`TurnTokenBudget`,
  `Settings.lead_turn_token_limit`, `LEAD_TURN_TOKEN_LIMIT`) is deleted: compaction bounds a
  run's context. Both agents register `pinned_limit_warning`, which from 72 requests or 72 tool
  calls on tells the model it has 8 tool calls left and must write its answer now. An Explore
  turn stopped at the limit names each plan it proposed with its gene count and asks to say
  continue, with no "Nothing was built" line. A turn stopped at the limit or cancelled keeps its
  own prompt in the thread's history when nothing of it settled (`settled_history(...,
  stopped=True)` in assistant-core); a failed turn keeps none, since its reply asks for the
  message again.

* **One live status line, one clock.** `content/liveLine.ts` decides the live line from one
  predicate: a status other than thinking stays; a reasoning part that streams last draws
  "Thinking..."; a running work line or streaming reply text draws nothing more; otherwise
  the status line says "Thinking...", so a held reply after a finished thought still moves.
  Both live lines read the seconds from `content/liveClock.tsx`. A thought whose first line
  is markdown symbols takes its next sentence as its title, or "Reasoning". The open-rows pin
  reads "The rows offered before this turn". `ToolEffect.role` gave way to `draws_a_line`
  and `reads`, and declarations build `ToolWords` directly. A search that waits inside a
  tool call says so on that call's own line (`WorkLine.waiting`, keyed by the call id
  `platform/running_call.py` holds while the tool runs), a wait outside any call stays on
  the status line, one lock in `TrackingWriter` writes a group's newest lines last, each
  running call keeps its own seconds, the clock restarts when the last part changes status,
  and a streaming thought that is no longer last draws as a finished one
  ([a turn shows its work as lines](decisions/a-turn-shows-its-work-as-lines.md),
  [a run's prompt only grows](decisions/a-runs-prompt-only-grows.md)).

* **An agent says what a result's genes do.** Both agents hold `run_enrichment`, the site's GO,
  pathway and word enrichment on the thread's result step, durable on the worker, which answers
  each analysis's ten best terms with their statistics, and `read_result_table`, one report of
  the result's first 300 rows in the site's columns. The hand-editing screens stay removed
  ([an agent reads what a result's genes do](decisions/an-agent-reads-what-a-results-genes-do-in-the-conversation.md)).

## 2026-12-06

* **The thread and the composer share one column.** The message list, the composer, its
  banners and a shared thread draw in `THREAD_COLUMN` (`components/ai-elements/rhythm.ts`),
  so replies and the composer align on a wide screen.

* **No run budget in the instructions.** `pinned_run_budget` is gone from both agents; the hard
  stop in `ai/lead/turn_budget.py` holds the limit
  ([a run's prompt only grows](decisions/a-runs-prompt-only-grows.md)).

* **The open rows are the rows offered before the turn.** `pinned_open_rows` reads
  `LeadDeps.rows_at_start`, so `suggest_next_steps` never re-announces the pin mid-turn and the
  model writes no second reply after its rows; a row line no longer carries its search name
  ([a run's prompt only grows](decisions/a-runs-prompt-only-grows.md)).

* **A thought reads by its title and its model.** A thought with no bold heading is named by its
  first sentence, cut to 80 characters; the live line and a finished thought carry the icon of
  the turn's model, and a turn shows one live line: a status other than thinking, or the
  streaming thought's "Thinking..."
  ([a turn shows its work as lines](decisions/a-turn-shows-its-work-as-lines.md)).

* **Every tool call is its own work line.** A turn draws one line per call, in stream order,
  with its action, reason and result; a read no longer folds into the write after it and reads
  no longer group by kind, so no line disappears when a write lands and every call shows what
  it returned. `WorkLine.lookups`, the grouping in `domain/work_lines.py` and the target and
  plural words of `ToolWords` are gone, and a thought draws between the lines around it
  ([a turn shows its work as lines](decisions/a-turn-shows-its-work-as-lines.md)).
* **Explore proposes a plan onto the thread's strategy.** A proposal's `onto_strategy` joins the
  plan's result to the strategy the thread holds by INTERSECT, UNION or MINUS. It is counted from
  the newest revision's recorded root genes, offered as "Build onto this strategy: <label>" with the
  root step and its revision, refused as stale when the root moved before the click, and a click
  pins the plan to the single agent with the root step to combine it with
  ([a thread answers in Explore or Build](decisions/a-thread-answers-in-explore-or-build.md)).

* **Every reply ends on questions.** A Build reply ends on up to two counted changes and one or
  two research questions, stored as `ask` rows that open an Explore answer; with no strategy it
  offers questions only. An Explore reply owes its one to three questions the same way, from the
  one fact `TurnMarkers.owes_rows`. Proposals, changes and questions make at most four rows
  (`RowOffer`). In a Build thread a question row says "(switches to Auto)", and a click switches
  the thread to Auto
  ([a Build turn runs one agent](decisions/a-build-turn-runs-one-agent-on-single-threads.md),
  [a thread answers in Explore or Build](decisions/a-thread-answers-in-explore-or-build.md)).

## 2026-12-05

* **The conformance run has the test account to itself.** Under parallel workers a served-tool test
  created and deleted a strategy while the conformance suite compared the account across a
  read-only call. Every `live_wdk` test now holds the account shared and the conformance run holds
  it alone (`tests/_support/account_lease.py`)
  ([verification gates](conventions/verification-gates.md)).

* **Both agents hold their instructions for the run.** The single agent and Explore register
  every pinned section with pydantic-ai's `on_change="append"`, so the text before the history
  stays byte-identical across a run's requests and the provider's prompt cache holds on OpenAI
  and Anthropic. The rows `suggest_next_steps` stores mid-turn and an EDA sheet a tool opens
  follow that call as a system note, and the next turn's instructions list them in place. The
  rows section reads "The rows offered most recently", which is true at the turn's start and
  after a mid-turn offer ([a run's prompt only grows](decisions/a-runs-prompt-only-grows.md)).

* **A separation tree reads in words.** An offer's tree and a run's sketch draw the words each
  combine node carries ("In both"), written by `combine_words`; `COMBINE_OP_LABELS` is gone from
  `@strategist/shared`
  ([one name for a strategy](decisions/one-name-for-a-strategy.md)).

* **A turn offers its result file once.** An export of the result in the columns the site shows by
  default is the file the change line's Download CSV gives, so the turn shows only the change
  line's link; an export in other columns or in TSV keeps its own, under the reply
  ([a result leaves the chat as the site's file](decisions/a-result-leaves-the-chat-as-the-sites-file.md)).

* **A copy is named as a copy.** `duplicateStep` names every step it copies
  `copy_name(source)` ("Predicted Signal Peptide (copy)"), and the last change reads "copied
  <source>" for a search equal to one the strategy held, so a round trip no longer lists its
  seed twice under one name or as new searches. A change row's action words join the step with
  "on" ("Set Version to SignalP-5.0 on <step>")
  ([one name for a strategy](decisions/one-name-for-a-strategy.md)).

* **The tree names a step as the server does.** The compact tree and the step list draw the
  step name the server sends (`step_label`), so an unnamed combine reads "In both" there too;
  the web's operator-label copy (`features/strategy/operators.ts`, `stepTitle`) is gone
  ([one name for a strategy](decisions/one-name-for-a-strategy.md)).

* **A comparison's caption counts in words.** `VariantComparison.caption` writes "1 variant, 1 gene
  in the largest" on the server, in place of the web's "1 variants"
  ([the server writes every line a researcher reads](decisions/the-server-writes-every-line-a-researcher-reads.md)).

* **A strategy has one step count.** Every size line counts the steps the site counts, its
  searches and transforms (`StrategyGraph.site_step_count`), so a two-search strategy reads
  "2 steps" on its work line and its change line alike; a first build of several steps is
  headed "Built the strategy"; the change line's counts and moved genes are written by the
  server
  ([a turn shows the strategy change it made](decisions/a-turn-shows-the-strategy-change-it-made.md)).

* **A count line says what it counts.** The lookups under a work line say what each read
  ("ran 3 search lookups, read the details of 3 searches, looked up species codes for a
  taxon"); `check_strategy` reports "Differs from the request: the scope differs" in place of
  "1 mismatch with the request"; an overlap states its Jaccard index to two decimals in a
  line the server writes; and the summary's label drops its count of sections and takes its
  caveat count from `TurnFacts.caveats_text`
  ([the server writes every line a researcher reads](decisions/the-server-writes-every-line-a-researcher-reads.md)).

* **A WDK label or value appears only as a value.** An unnamed combine reads as what it keeps
  ("In both") through `step_label`, which every researcher-facing step name now goes through;
  a variant states the
  values it differs by under each parameter's display name, in lines the server writes; an
  experiment on another site is listed without the site's id, which its site name beside it
  states; and the transform listing reads "Read the transform searches on <site>"
  ([the server writes every line a researcher reads](decisions/the-server-writes-every-line-a-researcher-reads.md)).

* **The server writes the summary's lines.** A facts step row carries its count text and its
  removal lines, the facts carry the result and size text, the off-card counts and each saved
  set's line, from the methods that write `TurnFacts.lines()`; `DataFacts` draws them and keeps
  no copy of the counting. A combine row names its step by `step_label` and no operator code,
  and the summary no longer draws the last change, which the change line owns
  ([the server writes every line a researcher reads](decisions/the-server-writes-every-line-a-researcher-reads.md)).

* **A comparison its own card shows opens no summary section.** `factsShowAnything` counts the
  variant counts `CountFacts` draws (`countsOffTheirCard`), not every comparison, so facts whose
  only content is a comparison drawn on its card no longer open an empty Strategy section
  ([a turn's records sit in a summary below the reply](decisions/a-turns-records-sit-in-an-appendix-below-the-reply.md)).

* **A stored row of a retired kind leaves the other rows drawn.** The web reads each stored row
  on its own and leaves out a row its schema refuses, as the server's `OnErrorOmit` does, so an
  earlier reply that stored one `other` row still shows its change rows. A row whose label is
  its action words draws them once
  ([a row click carries its row id](decisions/a-row-click-carries-its-row-id.md)).

* **A changed phyletic expression reads in taxon names.** The change line words an OrthoMCL
  `phyletic_expression` with `summarize_expression` over the site's taxonomy
  (`turn_change._phyletic_tree`, `ortho_taxonomy`): a set of genomes reads as the one genome,
  species, genus or clade that holds exactly it, so a change reads "at least 1 genome in each
  Plasmodium species (23 species) and no genome of Toxoplasma gondii -> all 63 genomes of
  Plasmodium and no genome of Toxoplasma gondii", not as the codes the site holds.

* **The summary never shows what will vanish.** The server marks the facts that show the
  strategy (`TurnFacts.shows_strategy`): only the settled facts of a turn that left the strategy
  as it found it. A streamed reply's preview facts never show it, and the web no longer drops it
  beside a change line on its own, so a section never appears mid-turn and then vanishes
  ([a turn's records sit in a summary below the reply](decisions/a-turns-records-sit-in-an-appendix-below-the-reply.md)).

* **The check reads an expression by its handle.** `check_strategy` reads each asked value
  through `stated_typing.resolved_stated`, the one reader the build tools use, so an `expr:`
  handle is compared as the expression it names, and a handle nothing holds is refused. A work
  line that groups reads of one target shows the last call's result, so a check run again says
  what it found ([a phyletic expression travels by handle](decisions/a-phyletic-expression-travels-by-handle.md),
  [a turn shows its work as lines](decisions/a-turn-shows-its-work-as-lines.md)).

* **A request for a comparison holds the strategy to nothing.** The strategy judge marks, for
  each mismatch, whether the researcher's words it rests on ask the strategy to find, drop or
  change a criterion (`JudgeMismatch.asks_the_strategy_to_hold_it`), and a mismatch that rests
  on a request for an answer, a comparison or a file is dropped (`JudgeVerdict.contradictions`)
  ([the single agent is the only Build agent](decisions/the-single-agent-is-the-only-build-agent.md)).

* **A route to another site is a link, never a row.** Every row kind is a change to this
  strategy, so no row can name a route; the route goes into the reply with its vouched
  new-conversation link. No check reads a row's label for a site name
  ([a read says where an organism lives](decisions/a-read-says-where-an-organism-lives.md)).

* **An organism another site holds is still a criterion here.** `organism_home` states that this
  site's orthology profile search names the organism, with its code, before the route to the sites
  that hold its genes; the single instructions say `GenesByOrthologPattern` finds genes here with or
  without orthologs in any OrthoMCL genome, held here or not, and that the ortholog transform
  reaches only organisms held here. The instructions stay inside their 6,000-character budget
  ([a read says where an organism lives](decisions/a-read-says-where-an-organism-lives.md)).

* **A file is made only when the researcher asks for one.** `export_result`'s description says
  so, and both agents' instructions keep a long list out of the reply and give its count, never a
  file; the line under a changed strategy offers the download
  ([a result leaves the chat as the site's file](decisions/a-result-leaves-the-chat-as-the-sites-file.md)).

* **Thoughts with nothing drawn between them are one thought.** The first of them opens to
  every text in order, and each later summary keeps its own title once
  ([a turn shows its work as lines](decisions/a-turn-shows-its-work-as-lines.md)).

* **A thought's title shows once.** A summary that opens on a bold line is named by it, and
  the opened thought shows the rest; thinking with no such line keeps "Thought" and its whole
  text (`content/thoughtHeading.ts`).

* **A thought draws before the work that followed it.** A reasoning part with text starts a
  new work-lines group, as text does, so a thought written before a build no longer draws
  after the build's line. Lookups still fold into the next action across a thought and draw
  with it ([a turn shows its work as lines](decisions/a-turn-shows-its-work-as-lines.md)).

* **A stored strategy opens with its record classes.** `thread_strategy_session` gives each
  step the record class its search lists under (`fill_record_classes`, the reader a write
  uses), so a turn that writes nothing still counts its steps in their own noun: "649 genes",
  not "649 records".

* **A count a tool returns names its noun.** The record-type noun (`counted_noun`,
  `counted_records`, `counted_in`) lives in `domain/count_words.py`; the strategy lines
  `check_strategy` reads say "count=170 genes", and the build payload and every step and
  strategy payload carry `countedIn` from their record type, so no tool result gives a gene
  count beside only the record type `transcript`.

* **A work line names the strategy, not its name or id.** Building, changing, reading, undoing
  or adopting a strategy says "the strategy", and an export says "the result", a step's name or
  the gene set, never the strategy's name or a WDK step id; an export counts its file in the
  record type's noun (`counted_records`), and a variant comparison's result lists every variant
  with its count (`VariantComparison.line`). The web draws a line's reason on its own muted line
  under the action ([a turn shows its work as lines](decisions/a-turn-shows-its-work-as-lines.md)).

* **A row under a Build reply is always a change the thread applies.** The `other` row kind is
  gone: the single agent offers add, replace, remove and change rows, and the finish row. A
  question, a file or another site is no row. A stored `other` row is dropped when read, and a
  turn that ends with no strategy owes no rows (`LeadDeps.owes_rows`)
  ([a row click carries its row id](decisions/a-row-click-carries-its-row-id.md),
  [a build turn runs one agent](decisions/a-build-turn-runs-one-agent-on-single-threads.md)).

* **A change row shows its exact action under the model's label.** A replace, remove or
  change_value label no longer has to open with the code-built action words; the row stores
  them as before and the web draws them in muted type under the label, so "Require high
  expression in both male and female gametocytes" is offered with "Set Samples to male
  gametocyte, female gametocyte, ... in <step>" beneath it. An add row's label still opens with
  its operator's words ([a row click carries its row id](decisions/a-row-click-carries-its-row-id.md)).

* **A required value left out is refused with the site's default named.** WDK creates and runs
  a step with no fill (`FillStrategy.NO_FILL`) and fills defaults only for the form it shows, so
  a published default can be an example nobody chose (`*reductase` for `GenesByText`).
  veupathdb-mcp `validate_parameters` refuses a statement that leaves a visible required value
  out and names the default its form starts at (`max_tm`, `99`), so the model states it;
  site-set values are still filled. The library change waits for its release; the live test
  `test_a_visible_required_param_left_out_is_refused_naming_its_default` passes once it is
  pinned ([a parameter the site sets is never asked for](decisions/a-parameter-the-site-sets-is-never-asked-for.md)).

* **A change row can rename its step.** A change_value row may state `step_name`, the name the
  step takes when its old name would no longer describe the values the change writes; the
  click writes it beside the values as `UpdateStepMetaOp` (`ai/single/row_writes.py`), on the
  site and here. A step name a model wrote is never regenerated from values, so the row
  carries the model's new name the way `update_step_metadata` does on the edit path
  ([a row click carries its row id](decisions/a-row-click-carries-its-row-id.md)).

* **The round-trip fact holds for a whole-genome input.** The single instructions state that the
  way back holds the input genes with an ortholog in Y and their paralogs outside the input,
  which an INTERSECT with the input drops, and that a whole-genome input has none, so an INTERSECT
  over every gene of the organism is no longer read as needed.

* **A clade in a species list is each genome under it.** On `GenesByOrthologPattern` a clade in
  `included_species` keeps a gene whose ortholog group holds a protein of every genome under the
  clade, and in `excluded_species` one whose group holds a protein of none; measured on QA
  PlasmoDB with 3D7, `FUNG` (369 genomes) included is 282 genes and excluded is 2632. The
  catalog's one string for the two parameters says so, and `lookup_phyletic_codes` points at it
  ([the two lists are the proposal](decisions/phyletic-lists-are-the-proposal.md)).

* **The check compares an asked value as the held value is compared.** `strategy_check._holds`
  reads an asked string through `same_param_value` after its token fold, so an expression the
  site's parse reads alike is held and a regrouping is a mismatch
  ([a held expression is compared by its parsed form](decisions/a-held-expression-is-compared-by-its-parsed-form.md)).

* **A combine subtree can be copied.** WDK gives a step one consumer, so a subtree used twice is
  a copy. `duplicateStep` copies its source and every step under it, each under a new id with its
  search, parameters, operator, colocation, weight, name and analysis kind, and joins source and
  copy under an INTERSECT; an ortholog round trip over a combine input transforms the copy
  (`domain/strategy/operations/apply.py::_copy_subtree`). An addCombine, a new-root addTransform
  or a wireInput that gives a step a second consumer is refused at the operation, and the refusal
  names duplicateStep (`operations/_graph_edit.py::_refuse_a_second_consumer`).

* **A recorded turn is snapshot as the text a researcher reads.** Vitest replays the stored
  chunks of three recorded turns (`apps/web/src/features/conversation/readview/fixtures/`)
  through `reduceSnapshot` and the thread components the app draws, opens every section, and
  compares the page's text with `__readview__/<turn>.txt`, so a wording change shows as a line
  diff in review. `yarn test` checks them; `yarn vitest run src/features/conversation/readview -u`
  rewrites them.

* **The ortholog fact keeps the round trip.** The single instructions state that genes "with
  (syntenic) orthologs in Y" are genes of the input organism, that the Y result transformed back
  with the same settings holds those that have one, and that only an INTERSECT with the input
  keeps them to the input genes; "their orthologs in Y" are Y genes. Step 6 says in one line that
  a tool that replaces or empties the whole strategy asks first, so the text stays inside its
  6,000-character budget.

* **A reply that names what it could not build stands.** The automatic check gives its judge
  the held reply, and the judge marks each mismatch the reply states plainly
  (`JudgeMismatch.reply_states_it`); only a mismatch the reply does not state sends it back
  ([the single agent is the only Build agent](decisions/the-single-agent-is-the-only-build-agent.md)).

* **A row opening names the values it states.** A change row's opening words a pick by the
  terms the row states when the sheet labels each of them, so a species row opens "(Organism:
  Plasmodium falciparum)" and not with the twenty strains the site expands it to
  ([a row click carries its row id](decisions/a-row-click-carries-its-row-id.md)).

* **The scripted single agent checks the strategy before it answers.** Each scripted Build arc
  (`strategist_scripted/models/single_arcs.py`) offers its rows and then calls `check_strategy`,
  as the instructions ask, so a mock turn's reply streams in its own step.

* **A reply a check may send back is not shown.** The reply gate holds the model's text while an
  output check could still send it back: the single agent's while the turn owes rows or a
  strategy check (`TurnMarkers.owes_rows`, `owes_a_check`), and both agents' while the turn is
  off topic. The accepted reply is written whole after the run, so a researcher never reads a
  draft that a check then withdraws
  ([a reply streams, and a draft the run discards is withdrawn](decisions/a-reply-streams-and-a-discarded-draft-is-withdrawn.md)).

* **Both agents read a site map built from the sites file.** `services/site_map.py::site_map_lines`
  writes one line per site from the config the process loads and `site_kind`: each genomics
  site's genes, VEuPathDB with the genes of every one of them, OrthoMCL with group and sequence
  records only. `ai/agents/site_map.py::with_site_map` adds it to the single and the Explore
  agents when each is built. The single instructions no longer name a site, state the ortholog
  transform as what it returns in place of a keep-or-carry recipe, and keep the count-compare
  rule without its examples. A work line does not show a tool's note, so the reader section
  says a note naming the researcher's next step goes into the reply with its links. The
  VEuPathDB site's display name in `deploy/sites/qa.yml` and `e2e-sites.yaml` is
  "VEuPathDB (All organisms)"
  ([a read says where an organism lives](decisions/a-read-says-where-an-organism-lives.md)).

* **The summary drops what the change line shows.** `data-strategy-link` and
  `data-strategy-meta` are deleted with their builders, payloads and cards; beside a
  `data-strategy-change` part the summary draws the facts without their steps, result, last
  change and result link, and a summary with nothing left is not drawn
  ([a turn's records sit in a summary below the reply](decisions/a-turns-records-sit-in-an-appendix-below-the-reply.md)).
  The change line carries its count as `data-count`, which the e2e result checks read.
  A stored thread that still holds either kind replays without a notice: the renderer's
  fallback (`MessageRenderer.tsx`, `RETIRED_DATA_KINDS`) draws a retired kind as nothing.

* **A row on an unlisted search is refused, not failed.** `search_sheet` reads the catalog's
  listing even when the caller names a record type, so a name the catalog does not list has no
  sheet and no definition read; `suggest_next_steps` refuses such a row with
  `search_reads.unlisted_search`, the catalog lookup `count_search` and the row counts give, so
  the agent corrects the name and the turn goes on.

* **A thought shows its angle brackets.** The thinking body renders `<...>` as text
  (`lib/markdown/htmlAsText.ts`), so a placeholder such as `<step>` is not taken for HTML.

* **The tier serves its own veupathdb-wdk-mcp.** A session that holds the WDK test credential
  starts `python -m veupathdb_mcp` on a free port with a service token of its own and the
  installed release's catalog snapshots (`tests/integration/mcp/_server_process.py`), so the
  served-endpoint and conformance tests run instead of skipping; a missing `OPENAI_API_KEY`
  fails the session. The control-test sample states its values in their decoded form.

* **A delete removes the threads it stopped.** `ConversationService.delete` reads the threads
  once (`removed_by_delete`, a `ThreadRemoval`), stops their turns and deletes exactly those
  rows and checkpoints, so a branch forked while the turns stop keeps its row and its turn.

* **The thread keeps only the expressions it still names.** At the turn end `held_by_handle`
  keeps a written `expr:` handle, and a `groups:` handle, only while an open question, an
  offered reading, a separation offer, a follow-up row or a parked call names it; the strategy's
  own expressions are read again from its steps
  ([a phyletic expression travels by handle](decisions/a-phyletic-expression-travels-by-handle.md)).

* **A changed row hides what an added row hides.** `_Labels.shown_in_order` drops a hidden or
  site-set parameter for both rows of the strategy change, so a changed row no longer lists a
  dataset URL or an organism the site set
  ([a turn shows the strategy change it made](decisions/a-turn-shows-the-strategy-change-it-made.md)).

* **The check in code marks a turn checked.** `strategy_check` sets
  `TurnMarkers.strategy_checked` for the agent's `check_strategy` call and for
  `check_before_the_reply` alike, so a turn the automatic check verified writes its case memory
  and its stop record says "checked"
  ([the single agent is the only Build agent](decisions/the-single-agent-is-the-only-build-agent.md)).

* **One genome read per site for every phrasing.** veupathdb-mcp 0.9.0b45 adds
  `sites_holding_organisms`, which reads each site's genome list once and matches every name
  against it; `organism_home` passes a read's phrasings in one call, and `get_parameter_options`
  refuses more than eight phrasings
  ([a read says where an organism lives](decisions/a-read-says-where-an-organism-lives.md)).

* **A route link outlives its node.** `turn_node` wraps the Explore, single and `apply_row`
  nodes: it rebuilds the state and records route links on the turn's markers, which the
  checkpoint now keeps. A clicked row's refused write and a link read before a card stay
  clickable in the reply
  ([a read says where an organism lives](decisions/a-read-says-where-an-organism-lives.md)).

* **Every phrasing of a missing organism is read at once.** `organism_home` reads the
  phrasings of a read's query together under one site budget, and each one says where it
  lives or which site did not answer, instead of stopping at the first that was not read
  ([a read says where an organism lives](decisions/a-read-says-where-an-organism-lives.md)).

* **A route names the site that holds the organism.** `site_route_sentence` links a new
  conversation on each site that holds the organism and on VEuPathDB, and says "both
  organisms" only for a route that is for two, a transform's or an experiment's; a read of a
  search that takes no input step is for the organism alone
  ([a read says where an organism lives](decisions/a-read-says-where-an-organism-lives.md)).

* **A transcript step's file has one row per gene.** `export_step_report` passes the step's
  view filter to `get_download_url`, which asks the transcript reporter for one transcript per
  gene; on QA PlasmoDB a step of 479 genes gave 483 rows before and 479 after
  ([the decision](decisions/a-result-leaves-the-chat-as-the-sites-file.md)).

* **A share shows the thread as its owner saw it.** The owner-read filter, the private-input
  and upload masking, the gene-diff share rule and the "Include what it read from your account"
  box are deleted; the dialog says that anyone with the link sees everything. Only the owner's
  handles and the downloads a viewer cannot open stay out
  ([a share shows the thread as its owner saw it](decisions/a-share-shows-the-thread-as-its-owner-saw-it.md)).

* **A catalog sync is awaited, never dropped.** veupathdb-mcp 0.9.0b44 keeps every study
  sync a catalog load starts and logs its failure; the api lifespan and the worker await
  `settle_catalog_tasks()` before they close the WDK clients, and the integration tier awaits
  it before it clears the tables a catalog load writes.

* **A test starts with no study cards.** The integration tier's autouse `no_catalog_writes`
  truncates the tables a catalog load writes (`veupathdb_mcp.migrate.OWNED_TABLES` but the
  content-addressed `embedding_vectors`) before and after every test, so a study card another
  test's catalog load synced no longer reads as published on that site.
  `embedding_vectors_cleaner` empties the vector cache for the tests that assert on it.

* **Every Build turn checks the strategy.** A single-agent reply that no check followed is held
  until `check_before_the_reply` runs the check in code; the judge now also reads a strategy with
  no step, and a criterion the researcher stated that no step holds goes back to the agent once
  ([the single agent is the only Build agent](decisions/the-single-agent-is-the-only-build-agent.md)).

* **An off-topic turn needs no rows.** The single agent's rows check and the off-topic redirect
  read one flag, `TurnMarkers.off_topic`, so an off-topic turn ends on its redirect instead of the
  failure text. The reader asks `remember` beside `off_topic`, and a request to remember is never
  off topic; it reads each attachment's name and media type
  ([a thread answers in Explore or Build](decisions/a-thread-answers-in-explore-or-build.md)).

* **A table row links by its whole key.** On QA PlasmoDB the record service refused an
  organism key without its project part (422, "expected: 2"), so veupathdb-mcp 0.9.0b43 keeps
  every part in `TableRow.key` and adds `TableRow.record_id`, the key without the project.
  A row is named by its id and linked to the page of its whole key
  ([a genome fact is read from the site](decisions/a-genome-fact-and-a-site-link-are-read-from-the-site.md)).

* **A record a table row names is one entry.** The row's `ReadFact` carries its record and
  page, the facts part titles the row with that link, and `TurnFacts.citable_records` reads
  it beside the listings; a table read adds no "Records read" line, so a 20-row table draws
  20 entries, not 40
  ([a genome fact is read from the site](decisions/a-genome-fact-and-a-site-link-are-read-from-the-site.md)).

* **A table row is cited by its record's key.** veupathdb-mcp 0.9.0b41 puts each row's
  primary key on `TableRow.key`, as the record page names it, and `read_search_table` cites a
  row by that key, never by its display name, so an organism row links to its record page
  ([a genome fact is read from the site](decisions/a-genome-fact-and-a-site-link-are-read-from-the-site.md)).

* **An id that cannot be linked stays text.** `render_note` writes a `[record:<id>]` the facts
  cannot cite as its bare id, with no link, where it dropped the reference and the id with it.
  Each row of `read_search_table` whose record name is a record id is a record the turn read,
  with the page of its record type, so an OrthoMCL group or protein a table read found links
  ([the product renders the facts](decisions/the-product-renders-the-facts-the-reply-narrates.md),
  [a genome fact is read from the site](decisions/a-genome-fact-and-a-site-link-are-read-from-the-site.md)).

* **A missing reason never blocks a tool.** `reason` is optional on every tool and comes
  first in its schema; a call with no reason, a long one or one with a digit runs, and the
  line cuts the reason to one line. The digit ban is gone: a count on a line comes only from
  the tool's summary, in `result`
  ([a turn shows its work as lines](decisions/a-turn-shows-its-work-as-lines.md)).

* **A read says where an organism lives.** `get_parameter_options` on an organism parameter
  whose query matches no entry names the sites that hold the organism and links a new
  conversation on VEuPathDB (`organism_elsewhere.py::organism_home`, which the write refusal
  reads too; a site that fails or misses the one-site catalog-load budget is named as not
  answered); the sentence that writes the VEuPathDB link records it as a route link, so it
  renders after a read and after a refused write. Text a researcher or the
  model reads says VEuPathDB, never the portal, and a study no genomics site publishes is
  labelled with VEuPathDB's site id
  ([a read says where an organism lives](decisions/a-read-says-where-an-organism-lives.md)).

* **A change line lists the genes it moved.** Each revision row keeps its root's gene ids
  (`strategy_revisions.root_genes`, at most 5,000 genes, never a partial list). The commit path
  reads the root the turn opened on before the turn's first write to the site, the epilogue
  reads the turn's last root, and a turn that wrote nothing to the site, such as a clear,
  reads both there; the change part carries `added` and `dropped`. The
  opened line shows "+N genes" and "-M genes", each with its ids, Copy and Download, by click,
  tap or keyboard; a share of a change that reads a private input shows the counts only
  ([a turn shows the strategy change it made](decisions/a-turn-shows-the-strategy-change-it-made.md)).

* **A turn shows the strategy change it made.** A turn whose writes changed the strategy ends on
  one `data-strategy-change` part: the changelog rows, the headline, the version's steps with
  their counts and marks, and the root count before and after, built in
  `domain/strategy_change.py` from the revisions the turn wrote and the site's parameter names.
  The web draws it under the reply as one line with a folded shape of the version, "now" on the
  newest line and Download CSV and the site link there only, in place of the result line; it
  opens to the changelog and the marked tree. The
  superseded badge and `data-strategy-revision` are deleted
  ([a turn shows the strategy change it made](decisions/a-turn-shows-the-strategy-change-it-made.md)).

* **A result leaves the chat as the site's file.** `export_result`, in both agents' toolsets,
  makes a CSV or TSV of a step or of a gene set (through the step that holds its genes) by the
  site's own `attributesTabular` report, and the file draws where the tool ran as a link to a
  Strategist route that makes a fresh site file each time. `export_gene_set`,
  the `get_download_url` tool, the standard-report download and the ids-only gene set file are deleted;
  Explore names a gene set only with leave. The gene table under a reply is replaced by one line of count,
  Download CSV and the site's link, and both agents' instructions put a long list in a file
  ([a result leaves the chat as the site's file](decisions/a-result-leaves-the-chat-as-the-sites-file.md),
  [a changed result shows one line](decisions/a-changed-result-shows-one-line.md)).

* **The library's download serves the format asked.** `veupathdb-py` 0.9.0b32 makes csv and tab
  through `attributesTabular` and json through the standard report, and `export_step_report`
  makes its file through it; `veupathdb-mcp` 0.9.0b40 takes that client.

* **Thinking reads as one folded line.** A reasoning part draws where it arrived as a muted
  `✻` line: "Thinking..." with a pulsing mark and its seconds while the model thinks, then the
  summary's first bold line as its name, or "Thought" when there is none, and a click
  opens the whole summary as markdown. The boxed reasoning disclosure is deleted
  ([a turn shows its work as lines](decisions/a-turn-shows-its-work-as-lines.md)).

* **A turn reads as a timeline.** The web draws each `data-work-lines` part where it sits in
  the stream, so a turn reads as talk, a group of work lines, talk, a group, the answer. A line
  is a `●` mark colored by its state, its action and its reason, with its result on a `⎿` line
  under it; a running line pulses and counts its seconds in that place, the folded lookups
  and the raw calls show when the line opens, and the turn-level "and N more steps" fold is
  deleted. The gene preview and the rows wait until the message stops
  streaming. Control tests, an EDA subset and recalled memories draw where their tool ran, and
  the appendix becomes an open summary of the facts, the strategy's state, the sources and the
  EDA setup ([a turn shows its work as lines](decisions/a-turn-shows-its-work-as-lines.md),
  [a turn's records sit in a summary below the reply](decisions/a-turns-records-sit-in-an-appendix-below-the-reply.md)).

* **Both agents know who reads their turn.** One section, `WHO_READS_YOUR_TURN`
  (`ai/agents/turn_reader.py`), tells the single agent and Explore that the researcher sees
  the work lines and the strategy but not the agent's judgment. The single agent's "Short"
  line is gone, and its instructions name the VEuPathDB site, never the portal
  ([a turn shows its work as lines](decisions/a-turn-shows-its-work-as-lines.md)).

* **Every tool states its action and its result.** assistant-core 0.9.0b12 (protocol 3.0.0)
  sends a summary's `action` and `result` as two fields, and every Strategist tool passes both:
  the action in the site's terms, the count only in the result. A running line names the
  call's target, and a declined, failed or unfinished call reads the tool's base form, which
  every declaration names
  ([a turn shows its work as lines](decisions/a-turn-shows-its-work-as-lines.md)).

* **A failed turn always ends its stream.** `run_turn` runs under one `turn_closed_on_failure`
  guard, which writes `error`, `data-turn-failed`, `finish` and `done` for any exception unless
  the turn already wrote its `done`. assistant-core 0.9.0b14 (protocol 3.0.1) ends a tail
  whose thread is deleted, for the turn that can then write nothing at all.

* **A cascade delete stops every turn it removes.** `ConversationService.delete` stops the turn
  of each thread `removed_by_delete` names (the thread, or the thread and every branch under a
  cascade) through assistant-core 0.9.0b15's `stop_turns_before_delete`, before any row goes.
  The repository's own subtree query is gone; the runtime's one names the threads.

* **A test run holds a database of its own.** The integration fixtures name the database
  after the run (`STRATEGIST_TEST_RUN`, which the xdist workers inherit) and the worker, create
  it at the start of the session and drop it at the end. Two runs on one Postgres server no longer
  truncate each other's rows while a turn is writing.

* **A phyletic pattern names a taxon.** veupathdb-mcp 0.9.0b39: a set entry of
  `write_phyletic_expression` is a code or the name of a clade, genus, species or genome, read
  from OrthoMCL's taxonomy to every genome under it, and a set leaves out the genomes its
  `excluding` entries name. `pattern_sets` reads each set's genomes and parts from the
  library's own sets, so a reported set size counts the same genomes the expression names
  (veupathdb-mcp: `decisions/a-pattern-set-names-a-taxon.md`).

* **A phyletic expression travels by handle.** `write_phyletic_expression` returns an `expr:`
  handle, the thread's checkpointed domain keeps the expression, and every tool that reads
  stated values reads the expression the handle names; each call's agent state holds the
  domain's own written expressions and computed comparisons
  ([a phyletic expression travels by handle](decisions/a-phyletic-expression-travels-by-handle.md)).

* **A combine step has its own shape.** `addCombine` carries a `CombineStep` (its operator,
  an optional name and colocation parameters) and no search name, so the documented way to
  add a criterion, a leaf at a new root and then a combine with the root, is accepted.

* **The pipeline's last commit is recorded.** `30c42c108` on `main` (release `v0.9.1-a29`) is
  the last commit that holds the multi-agent pipeline
  ([the single agent is the only Build agent](decisions/the-single-agent-is-the-only-build-agent.md)).

* **A turn shows its work as lines.** The turn runner writes a `data-work-lines` part: one line
  per action, the tool's own summary and the reason the agent gave in the call, with the
  lookups before it folded in and reads that led nowhere grouped by kind; a count states only
  the calls that returned, one per target, and a declined or failed action keeps a line of its
  own. A search or
  write tool takes a required `reason` of at most 80 characters with no digit in it. The web draws the lines under the
  reply, closed to the first and a count, and the per-call trace and its anchor are deleted
  ([a turn shows its work as lines](decisions/a-turn-shows-its-work-as-lines.md)).

* **Explore's replies end on rows.** Each reading Explore proposed is a build row under its
  reply, with the count it measured, and the questions it passes to `suggest_questions` follow
  as question rows. A build row switches the thread to Build and pins its plan to the single
  agent; a question row goes to Explore. The Build it button, the readings card and its phase
  are deleted
  ([a thread answers in Explore or Build](decisions/a-thread-answers-in-explore-or-build.md)).

* **What the pipeline left behind is deleted.** The operational spec keeps only what an offered
  reading and a controls offer read; the code that had no other reader went with it, among it
  the orthology round-trip rule, so `WDK-MAP-009` is withdrawn. An adopted controls offer
  records its step words, a row's count marks a slow search, and a Build turn on an unreadable
  stored strategy stops at the single node
  ([the single agent is the only Build agent](decisions/the-single-agent-is-the-only-build-agent.md)).
  Ten more decisions that governed only the pipeline are superseded and the rest that named
  it are rewritten. The backlog item on corpus plans with an analysis below the root left with
  the requirements it measured, and the UAT flows wait on a rewrite
  (the UAT flows follow the single agent).

## 2026-12-04

* **The single agent is the only Build agent.** The graph is `route -> apply_row | explore |
  single -> finalize_turn`; the Lead, the FRAME, execution and verification sub-agents, the
  investigation ledger, the thread's requirements, `propose_changes`, the evidence card, the
  spec checks inside the write tools, the scripted pipeline arcs and the `build_agent` setting
  with its column are deleted. The web drops the part kinds only the Lead emitted, the rail's
  requirement review, the trace's phase groups and the Settings rows for the removed roles;
  `explore` is the one role a researcher picks, and the composer reads attachments with its
  model. The strategy a turn found is recorded before a clicked row applies, the case memory
  is written from the built strategy and the check, and a picked reading reaches the single
  agent as its message
  ([the single agent is the only Build agent](decisions/the-single-agent-is-the-only-build-agent.md)).
  Thirty-seven decisions that governed only the pipeline are superseded; of the 35 others that
  named it, 20 more are superseded and 15 are rewritten for the single agent. Every tool the
  single agent holds writes a tool summary. An EDA export's cut is on the scale the compute's
  effect-size label names, which the tool's description and its argument say, and the agent
  states the researcher's cut on that scale. A gene set note waits for a checked turn, as a
  case does. `conversation_analyses.subset_previewed` is dropped with the Lead's preview read,
  and the `build_agent` column never reached a release. Code the deletion left with no caller
  is deleted, its tests with it. The e2e specs that covered only pipeline cards are deleted and the
  rest wait on a recording (`the-e2e-specs-follow-the-single-agent`).
* **A clicked row that wrote and then failed records the write.** `apply_row` reads the
  written strategy before and after the row, as the write wrapper does, through one function
  (`record_writes_since`), so the preview, the budget text and the snapshot see a partial
  write; an applied row counts as one write.
* **A criterion the site lacks outlives a park.** The lookup records it on the checkpointed
  `TurnMarkers.unavailable_criteria`, and `check_strategy` reads it there.
* **Every unnamed search step is named at commit.** The commit, the tree build and the
  materialize path title each search step no one named from its search's sheet
  (`services/strategies/step_names.py`), on every agent, so a commit is refused when a sheet
  does not read.
* **A single Build turn ends on two to four rows.** `suggest_next_steps` refuses another
  count as a validation retry, and the single agent's output validator `end_on_rows` sends a
  reply back until the turn offered rows (`TurnMarkers.rows_offered`). The live single-agent
  tests assert only these guarantees and the built count, not which rows or strategy a broad
  goal gets.
* **The single agent holds the Lead's and the build pass's tools.** It adds
  `run_control_tests_on_step` (durable and sequential, read under the thread's attached
  control sets, parked under phase `single`), `compare_search_variants`,
  `update_step_metadata` and `add_step_filter`; a test pins the tools it lacks to the phase
  dispatch and the build pass's scratch. `add_step_filter` now writes through the commit path
  as a `setStepFilter` operation on both agents, so a filter reaches the site with the call;
  a batch still refuses only the three kinds that remove steps (`RemovingOperation`).
* **A single-agent write that empties the strategy asks first.** `clear_strategy` on the
  single agent runs the Lead's clear, and a `delete_step` whose cascade takes every step
  (`leaves_no_step`, read from the graph) asks "Clear the current strategy (N steps, M
  genes)?" through `ask_before_replacing`; a delete that leaves a step standing still runs at
  once
  ([a build turn runs one agent on single threads](decisions/a-build-turn-runs-one-agent-on-single-threads.md)).
* **A turn names only the search steps that stand.** The record of added steps drops a step
  removed or replaced later in the same turn, on both agents, and the budget report says
  "search step", since a combine runs no search and is not counted.
* **A single-agent turn names the steps it added.** The write wrapper records each search step
  a write added, measured from the step ids before and after the call, on
  `TurnMarkers.added_searches`, so a budget stop names them as it does on a Lead thread. A
  step no words stand for is named by its display name alone. `RunArgs.model_all` carries
  `--model-all`, and `drive_run` and `drive_respond` apply the pin.
* **A single agent's writes mark the turn.** Every call of the single agent outside the reads,
  and every EDA export, records a strategy write on the turn markers when the written strategy
  moved, and a clicked row that applied counts as a change. The stop reply, the budget report,
  the "not saved" fact and the gene preview all read the markers
  ([a changed result shows one line](decisions/a-changed-result-shows-one-line.md)).
* **A changed result shows its first genes.** A single-agent turn whose strategy changed
  writes a `data-gene-preview` part: the root's first ten genes with product and organism,
  read once through the turn's reads, and the link to the site's result table, drawn under
  the follow-up rows. A read the site did not answer names its reason and shows no genes
  ([a changed result shows one line](decisions/a-changed-result-shows-one-line.md)).
  An answered approval card shows the question its last answer was given to, a typed message
  over a parked replace card forgets the revision it asked about, and an eval case that
  opened no thread raises its own error.
* **The corpus grades rows by what they offer.** On the single agent, `endsOn: consult` is
  met only by a turn whose follow-up rows hold an `add_step` row, and those rows' labels are
  graded as a card's options; `uat-dry-a-plasmodb` asks for two. Each case is graded on the
  build agent its thread stored, and a thread that stored another agent than the run names is
  an error case. A call counts as refused by the repetition guard only when its result opens
  with the guard's own answer.
* **A saved run is graded on its own agent.** Each part of a run directory records the thread's
  stored build agent in `turn_settings.json`, and the saved-run grader reads it and the last
  part's follow-up rows the way a live run does; a directory that records no agent, or two, is
  refused. A live case whose threads stored two agents is an error case.
* **A name and its value are joined one way.** Strategist takes veupathdb-py 0.9.0b31 and
  veupathdb-mcp 0.9.0b38: `veupathdb.wdk.shown_name_of` is the one trailing-colon rule, and
  `domain/shown_name.py::ShownName` reads stored names through it. `name_joint` ends a name
  in `<`, `>` or `=` with one space and any other name with a colon, and `named_value` writes
  a value after it; a facts row carries the joint as `ParameterFact.name_joint`
  (`domain/parameter_fact.py`), which the web shows as served. A card value's facts row no
  longer repeats its own text as a note. A card
  option's count moves out of its label into its description, with thousands separators. The
  devtools transcript joins through `named_value`.
* **Strategist takes veupathdb-py 0.9.0b30 and veupathdb-mcp 0.9.0b37.** A parameter's name
  reads without the site's trailing colon: `WDKBaseParameter.shown_name` strips it, and every
  `ParameterInfo.display_name` the tool server returns reads it. A value shown beside its
  parameter is written after the name and a colon (`domain/named_value.py`), in card options,
  measurement clauses, one-sided notes, facts rows and follow-up rows. A name stored with an
  older revision loses its trailing colon when `BoundValue` and `Criterion` read it back.
* **A search is named through one reader.** `search_display_name` moves to
  `domain/search_names.py`; the discovery gate, the organism reach sentence, the upload offers
  and the record classes name a search through it, so none shows the site's markup. A
  follow-up row binds its values as chosen, with its label as the reason.
* **A build turn runs one agent on single threads.** The `single` node runs
  `ai/single/agent.py::build_single_agent` through the Explore node's runner and parks its cards
  under phase `single`, which resumes there. It writes through `inner_context` with a spec that
  states only the goal, asks before `build_strategy` over a strategy that exists and before
  `replace_subtree` at the root, runs a delete or a one-step replace at once, and writes a
  phyletic expression as text (`write_phyletic_expression`). A Build turn of a `single` thread
  reads the message's flags only. A delete it cannot place names `build_strategy`
  (`DeleteSurface.SINGLE`), and `step_columns` names no write tool
  ([a build turn runs one agent on single threads](decisions/a-build-turn-runs-one-agent-on-single-threads.md)).
* **The single agent holds every build path the Lead offers.** It undoes through the Lead's
  undo target (`revision_ops.undo_target`), inserts a saved strategy, runs a controls
  separation and adopts its measured strategy, places a study step through
  `export_the_analysis`, and asks through `consult_user` and `ask_eda_cut`. Every write that
  replaces the whole strategy asks through `ask_before_replacing`, which keeps the asked
  revision on the checkpoint and asks again when the strategy moved. The mock model has a
  `single` role and three arcs (`single-build`, `single-row`, `single-replace`); a mock
  thread builds, clicks a row and applies it, and replaces a strategy after a yes. The web
  shows the question the api wrote, its latest while the call waits, on the generic approval
  card and on the separation card, and says when an adopt ran unasked. A no drops the asked
  revision. The undo rebuilds the stored tree and asks nothing.
* **A thread keeps the build agent it was created with.** `conversation_modes` gains
  `build_agent` (`pipeline` or `single`). Only a request that creates a Strategist thread
  reads the `BUILD_AGENT` setting; another assistant's thread stores `pipeline`. A fork or a
  copy takes its source's build agent. A thread made before the column, and a fork or a copy
  of a thread with no row, run the pipeline. The route node sends a Build turn of a `single`
  thread, and a resume it parked, to the `single` node; Explore turns are unchanged
  ([a thread answers in Explore or Build](decisions/a-thread-answers-in-explore-or-build.md)).
* **Follow-up rows are stored and a click is applied by id.** `suggest_next_steps`
  (`ai/single/rows.py`) stores the turn's rows on the thread (`domain/follow_ups.py`,
  `FollowUpRows`), replacing the rows shown before, and writes one `data-follow-ups` part. Row
  ids run on across the thread, so a click from an older reply never names a newer row. Code
  appends the finish row, sets each change row's `target_revision` and `action_words` from its
  step, refuses a label that does not open with the words code builds from the row's action
  and values in the site's display words (read through `bind_values` on the search's sheet,
  its dependent vocabularies read under the step's values), refuses a stated value the reader
  gives back nothing for, reads every row's values by the site's rules, names the step an add
  or replace row writes at commit as every unnamed search step is named, and measures an add row's
  joined count on the built root; an expensive or slow search shows no count. A copy for
  another account drops the rows. A click rides `ChatRequestBody.rowId`; on a `single` thread
  the route node sends it to `apply_row` (`ai/graph/apply_row_node.py`), which reads the
  site, applies the row through the commit path the agent's tools use, closes it and records a
  `RowOutcome` on the turn's markers. A row whose step changed since it was stored applies
  nothing and is reported `stale`, one whose site did not answer is reported `site_not_read`,
  and an applied row writes a `data-graph-snapshot` part; an id no longer open, a finish row
  and an other row apply nothing and reach the agent as words
  ([a row click carries its row id](decisions/a-row-click-carries-its-row-id.md)).
* **A strategy is checked against the request.** `check_strategy`
  (`ai/single/check_strategy.py`) runs the deterministic checks of
  `domain/strategy/strategy_check.py` (no strategy, more than one root, a step with no count or
  a count of 0, an asked search, value or operator the strategy lacks) and an INTERSECT of
  organisms no transform joins, read for the tree it checks through
  `tree_cross_organism_refusal`, which reads the organism marks, dataset organisms and taxa the
  same way the tree write does (`marked_tree_organisms`). One judge call on the turn's model, with the
  capabilities every agent carries and the run's model settings, metered to the turn, lists
  only contradictions of the researcher's words; a judge that fails or is declined leaves the code checks
  and a `not_reviewed` mismatch, so the turn goes on. `search_for_searches` takes an optional
  `criterion`; the latest lookup of a criterion decides whether the turn holds it as one the
  site has no search for (`LackingCriteria`), which the check reports and the judge never
  counts as a mismatch ([a step says what runs](decisions/a-step-says-what-runs.md)).
* **The corpus grades outcomes either build agent can produce.** `evals run --build-agent
  pipeline|single` sets `BUILD_AGENT` for the run and grades every case on that agent:
  `ExpectedOutcome.graded_on` drops `verified`, the check counts and `turnFactsMentions` (the
  pipeline's facts wording, moved out of `turnReplyMentions` in three cases) for a single-agent
  run, and a single-agent turn that ends on follow-up rows meets `endsOn: consult`. The count
  case, now one case (uat-s14), takes its count from a build of `GenesByGeneType`, from a
  reply that states a count `count_search` returned for that search, or from a reply that
  names the site record and states a count `read_search_table` returned, judged for drift as
  a built count is and held to the unit the site counts in (`expected.countSource`); a site
  record read is provenance
  ([a count is answered from the site](decisions/a-count-is-answered-from-the-site.md)). The
  declined offer of N7 is a typed message, and its outcome is the unchanged strategy, not the
  pipeline's refusal sentence ([the curation rubric](conventions/eval-curation-rubric.md)).

## 2026-12-02

* **Both bounds of a range are held.** A stated range is two requirements with one side each.
  `identified` matched a requirement by its kind and words alone, so the upper bound took the
  id of the lower one and was dropped, and the build was refused on the value that met it. It
  matches the side too, and FRAME's requirement list names the side
  (a requirement carries a typed value).
* **A failed model request is sent again, and a cut-off one ends the turn.** Every agent built
  through `agent_capabilities` carries pydantic-ai 2.77's `RetryOnModelErrors` for an empty,
  unusable or transient response (three attempts, the SDK's own retries replaced), and a stream
  that ended before the provider's terminal event fails the run as a provider failure. A call the
  output token limit cut off ends the turn on `CUT_OFF`; its call shows as a refused call in the
  trace, never as a card. Validated arguments are not read onto the cards: the library keys them by
  parameter name, so a card tool that takes one model would show its fields nested under it
  ([a failed model request is sent again before anything of it is
  shown](decisions/a-failed-model-request-is-sent-again-before-anything-is-shown.md)).
* **Every paid call is priced once and charged through one writer.** `RunPricing`
  (`ai/capabilities/metering.py`) is the only caller of `assistant_core.cost.cost_for_run`
  and `charge_spend` the only writer of `quota.accumulate`; the Lead's delta and residual,
  the stopped sub-agent pass, the running dispatch card, the Decisions price and the audit
  charges go through them, and a test holds both to that module. `charge_spend` says whether
  the rows hold the spend. The unused `AgentDeps.meter` and the `billed` flag it fed are gone.
* **The deployment's own calls are metered.** The injection judge carries
  `deployment_runs_metered()`, and both embedders report each request's billed tokens to the
  reporter `install_spend_reporters` installs (runtime `assistant_core.embeddings.usage`,
  catalog `veupathdb_mcp.embeddings.usage`), priced at the genai-prices snapshot for
  text-embedding-3-large. Each lands in the spend scope open where it ran (`spend_to`, the
  scope the Decisions sink became): the Lead, route and Explore nodes count it in the turn;
  the turn runner charges what no node counted when the turn ends; the dispatcher charges a
  message's judgement to its sender; the memory search and edit routes and the audit review
  job charge the researcher. A paid call in no scope is logged
  ([Decisions spend is metered](decisions/decisions-spend-is-metered.md),
  [one injection judge](decisions/one-injection-judge-and-what-a-failed-judgement-means.md)).
* **An OpenAI cache write is metered at its price.** OpenAI bills a 30-minute cache write
  at 1.25 times input, and the catalog's OpenAI meters charged it at nothing, so a turn's
  metered spend was about half its bill. `ModelEntry` refuses a meter whose cache write
  costs less than its input. A Decisions answer is priced at gpt-6-luna's cache rates, so
  its cache writes are charged too.
* **The tester-facing backlog is empty.** Each of its six items was replayed three times on QA
  on 0.9.1a25 and gpt-6-luna. A phrase in an OR search, a sample shown again and an
  obsolete term the researcher allowed already held; a count a filter removed, a count
  before an edit and a domain comparison hold with the changes below.
* **A combine states what it removed.** Each step row of a combine whose result lies within an
  input carries how many records it removed from that input, from the counts the site holds
  (`StepFact.removals`). `domain/strategy/combine_sides.py` names those inputs for every
  operator, and the zero-combine caveat, the combine-count check and the membership reading
  read it there
  ([the facts](decisions/the-product-renders-the-facts-the-reply-narrates.md)).
* **The Lead reads the last change the facts show.** `get_live_strategy_state` returns the
  strategy's last change with the result's count before and after it, from the same
  `the_last_change` the facts part reads.
* **A criterion link follows the requirement that replaced the one it named.** A message
  that replaces a held requirement moves every link of the planned spec to the new one
  (`PlanState._hold`, `requirement_lifecycle.followed_links`, `requirement_lifecycle.relinked`),
  and FRAME's workspace prints the requirements each criterion answers by number, so a
  one-value edit keeps its links and raises no drop card. A link FRAME moves from one held
  requirement to another on the same parameter retires the first as replaced
  (`requirement_lifecycle.moved_links`)
  (a criterion links the requirement it answers).
* **The Lead reads the catalog for a comparison.** The Lead holds `search_for_searches`,
  `get_search_overview` and `get_parameter_options` (`ai/lead/lead_catalog_reads.py`), thin
  wrappers over the reads FRAME and Explore call, each described for the Lead. Asked how a
  search by one parameter compares with a search by another, the Lead finds the second
  search and reads the entry its vocabulary holds before it counts, instead of asking the
  researcher for it ([a count is answered from the site](decisions/a-count-is-answered-from-the-site.md)).
  The other-sites note of `search_for_searches` names no tool, since the Lead holds no
  `read_experiment` ([another site informs](decisions/another-site-informs-and-never-binds.md)).

## 2026-12-01

* **Strategist takes assistant-core 0.9.0b10.** The event writer joins the deltas of one part
  that arrive within 0.1 s into one row, and a stopped or failed turn closes the text and
  reasoning parts it left open (`close_open_parts` in `ai/conversation/turn_runner.py`). The
  worker and the chat debugger open the writer with `async with`, so the last held delta is
  written however the turn ends.
* **A reply streams as it is written.** Explore streams the model's text and the Lead the
  `prose` of its answer call, each after the facts it is rendered from; a draft the run
  discards is closed as withdrawn, and the Lead's answer call stays in the trace with its
  prose held out of its rows
  ([a reply streams](decisions/a-reply-streams-and-a-discarded-draft-is-withdrawn.md)).
* **A thread that has logged its last turn end answers its tail with 204.** A durable task
  counts as in flight while it is pending, running or holds a result not yet delivered
  (`result_ready`). A `resuming` row counts only through the open log of its completion
  turn, so a tail asked for after that turn's `done` and before the worker marks the row
  complete no longer waits for a `done` that never comes
  (`services/conversations/turn_liveness.py`, assistant-core 0.9.0b9 `task_answer_is_due`).
* **Every e2e run starts on a new database.** `scripts/e2e-wire.sh` recreates `db` with the
  stack, so a row a failed teardown left behind never reaches the next run.
* **A send waits while the thread follows a turn.** While `useChatRuntime` reads a turn
  through the tail, the thread reports itself running, so the composer offers Stop and no
  second request starts beside the follow. Two requests at once let the follow take the
  SDK's active response, and an approval given during the next stream was written over and
  never sent. The e2e `ChatPage.answerCard` waits out the turn a card's answer resumes;
  `approveCard` and every Deny or No answer go through it.

* **A tool's read budget starts at each send.** `read_in_time` takes the read as a function
  and runs it under veupathdb-py 0.9.0b29's `send_budget`, so each request of a sample, a
  column read, a count or a gene lookup has the tool's budget from its send, and time in the
  turn's line, at the gate, in the site's slots, in the strategy line or behind a write on
  the same login no longer fails the read. A sample whose second window waited in the
  turn's line past the budget now reads both windows. The column report no longer names its
  own budget; the read's budget bounds it. The WDK rename at the turn end and a reading's
  check against the site run under `send_budget` too, and the in-process budgets of the
  gene lookup and the phyletic builder are `RESOLVE_SEND_SECONDS` and
  `PHYLETIC_EXPRESSION_SEND_SECONDS`, each no larger than its served tool's whole call
  (`decisions/an-expensive-search-waits-in-one-line-across-the-deployment.md`).
* **A step the commit refuses is never answered as added.** The parameter check's refusal of a
  new step is that step's push error, as a refusal of a held step already was, and a combine
  not ready to build is named with its reason. `CommittedTree.not_on_the_site` is the one list
  of the steps a commit left off the site: `CommitResult.failures`, the build outcome and the
  snapshot log read it, so `create_eda_step`, `apply_operations` and every other write tool
  answer with the reason. The facts part shows a step's push error and no count for it.
* **A strategy's WDK name has one home.** Every push reads the thread's name under the
  strategy lock and sends `naming.name_wdk_carries`: the thread's name, else the request's,
  else the root step's label; the stored AST and the graph take the same value, so a sidebar
  rename during a turn reaches the turn's next push. An empty name is the one sign of an
  unnamed thread: assistant-core 0.9.0b8 stores an empty name for a thread created with
  none, so `/open` with no ids makes a thread its first turn titles, and a branch, copy or
  duplicate of an unnamed thread is unnamed; the runtime's revision `2026_12_01_0007`
  clears the placeholder names threads stored before. The turn end writes WDK only with a title, and
  `name_for_the_push`, the turn end's put-back and the placeholder fallbacks are gone.
  `check-wire-recordings` refuses a recorded strategy write named "New Conversation" in a
  cassette recorded from `NAMES_CHECKED_FROM` on.

## 2026-11-30

* **The scripted cross-organism arc asks the mapping direction on the card.** Its Lead frames
  and parks `consult_user` with the card the pass left, as the product does for a two-input
  INTERSECT on a site that serves the orthology transform; the refusal is kept for a site
  that serves none. FND-4 asserts the card and its two mapping options.
* **An Explore turn waits for one off-topic question, not the message reader.** In Auto the
  route node starts the route decision, a Decisions check of the reader's `off_topic` flag
  and the full reader together; Explore waits for the first two and cancels the reader, and
  Build keeps the reading on the message's turn markers so the Lead reads the message once,
  unless the site's own edits changed the strategy the reading saw: then the Lead reads again.
  Explicit Explore asks only the check; explicit Build and a resumed turn read as before.
* **Strategist no longer reads a message as an audit request.** The reader's `audit` flag and
  the `gene_model_audit` classification are gone, with the Lead's one-sentence refusal and the
  failed-check exception they carried; a question whether a gene model is right is a research
  question like any other. Gene-model audits stay the separate audit assistant.
* **The OpenAI lineup moves to the GPT-6 series.** GPT-6 Luna is the default and the small
  entry, GPT-6.1 Terra the standard entry, GPT-6.2 Sol the flagship, and GPT-6.2 Astra runs
  only on a researcher's own key; GPT-5.6 Luna, GPT-6.1 Sol and GPT-6 Astra leave the catalog.
  Each OpenAI entry carries its own prices, and a prompt above 272K input tokens is metered at
  the long-context prices.
* **A message the injection screening refuses offers Edit, not Try again.** The refusal
  carries its own code (`INPUT_REJECTED`) and one sentence; the web reads the code
  (`isInputRejected`) and the failure notice opens the editor on the refused message,
  since sending the same words again would be refused again.
* **E2E specs wait as long as a live site takes.** A record run gives each test 15
  minutes (replay keeps 3), the fork wait takes 2 minutes, and F10 waits for the cancel
  request only after Planning shows.
* **An e2e replay no longer depends on order or on time.** veupathdb-py 0.9.0b26 and
  veupathdb-mcp 0.9.0b32 are taken: replay keys a step id as the request that created it,
  answers a read every user is answered alike from any recording of it, and no longer
  breaks an EDA permissions body; a control run names its strategy by its steps, not a
  random id. `slow_count_seconds` (`SLOW_COUNT_SECONDS`, 10 s) is a setting, and the e2e
  stack sets it to a day, because the slow mark follows how long a count waited on the
  live site ([a slow search is counted once](decisions/a-slow-search-is-counted-once.md)).
  The dismissed and saved strategy specs take a fake WDK strategy id from the test's own
  id (`fakeWdkStrategyId`), not the clock.
* **The e2e tier is back to the portal and six component sites.** QA portal and QA FungiDB
  answer again, so `e2e-sites.yaml` lists them, the default site is the portal again and
  the `servesSite` skips are gone
  ([tests run against the QA sites](decisions/tests-run-against-the-qa-sites.md)). The e2e
  fixture waits `WIRE_CONTROL_TIMEOUT_MS` (60 s) for a test's begin and end, because
  writing a large recording takes longer than an action.
* **QA moved to build 72 and OrthoMCL to release 9.** veupathdb-py 0.9.0b25 and
  veupathdb-mcp 0.9.0b31 are taken. 0.9.0b23 redacts each recorded test with its own
  credentials, so a record run's writes no longer slow down as it goes; 0.9.0b24 keeps a
  record type's search list per login, so a combine reads the same requests in every
  test; 0.9.0b30 reads a release 9 group id (`OG9r1_0000001`). Release 9 holds 888 genomes
  (Plasmodium 63, Cryptosporidium 19, APIC 142), retires `osat` and `atha` for `osnp` and
  `athc`, and spans 10,111 Plasmodium groups, past the group cloud's cap, so a genus
  comparison reads Plasmodium in two halves. Every recording these read was recorded again,
  and the tests read whole genera from the recorded taxonomy.
* **The e2e recordings are the build 72 set.** 172 tests recorded on the portal and six
  component sites at QA build 72 with veupathdb-py 0.9.0b25, with the stack recording:
  183 of 189 pass against QA and 149 of those replay clean; the misses left are listed in
  the backlog item.
* **The OrthoMCL eval cases are restated on release 9.** Nine expected expressions are
  rebuilt from the recorded taxonomy by each case's own rule and every count was measured
  again on 2026-11-30; the group lookup names `OG9r1_0000005`. QA OrthoMCL reports build
  8.2 for the release 9 data, so the cases keep that label. On QA every Pfam domain of
  `GroupsByPFamIdOrKeyword` returns 0 groups, so the kinase case fails there until the
  site loads them; its count stays the release 8 count.

## 2026-11-29

* **A strategy is edited in chat or on the site.** Strategist has no hand editor. The routes
  only the editor called are gone: step counts, step records, the parameter specs, the
  dependent refresh and the validation, the record-type and search listings, the dataset
  save, the saved-strategy insert and the EDA `export-step` action. `POST
  /conversations/{id}/operations` takes `deleteStep` and nothing else, and every other kind is
  a 422; `DeleteEdgeOp` is gone because nothing builds it. Inserting a saved strategy and
  exporting an EDA analysis send a chat message, so the model places the step
  ([a strategy is edited in chat or on the site](decisions/a-strategy-is-edited-in-chat-or-on-the-site.md)).
* **The e2e tier records on five component sites.** `e2e-sites.yaml` lists plasmodb (the
  default), toxodb, cryptodb, tritrypdb and vectorbase, because the QA portal and QA
  FungiDB do not answer and a record run needs a catalog snapshot of every listed site. A
  spec that names the portal or fungidb skips (`servesSite` in the e2e fixtures)
  ([tests run against the QA sites](decisions/tests-run-against-the-qa-sites.md)).
* **The first e2e recordings are committed.** 160 tests recorded on QA PlasmoDB build 71.
  The recording proxy signs the test account in again for each test (veupathdb-py
  0.9.0b22), so a test's recording holds what a new login sends, as replay makes each test
  a new user; the record run replays only the specs it kept and writes the merged set even
  when that self-check fails; the e2e catalogs live in a volume of their own; the
  recordings check still refuses the word password anywhere but the site's own
  password-page links, and the account password in any encoding; and
  the scripted model serves a deployment with no portal
  ([E2E replays recorded WDK](decisions/e2e-replays-recorded-wdk.md)).
* **The e2e database starts empty on every start.** Its data directory is a tmpfs, so
  the database `POSTGRES_DB` names is made each time and the dev volume is never read. The
  merge and refresh steps of `scripts/e2e-wire.sh` run their command in the wdk-wire
  service (`wire_command <options> -- <command>`)
  ([E2E replays recorded WDK](decisions/e2e-replays-recorded-wdk.md)).

## 2026-11-28

* **A round trip grounds its ortholog requirement.** The transforms that answer an ortholog
  requirement may also target the organism a non-transform step runs on, the return leg of a
  round trip; every asked organism must still be a target
  (`link_grounding.ground_ortholog`).
* **A typed approval is read by a model.** Typed words over a card, an inner sub-agent card
  or a declined offer approve only when one Decisions predicate reads them as nothing but a
  yes (`approval_reader.approves`); a failure, a refusal or a refused key is no approval, and
  the scripted deployment approves the `assent` arc. The approval phrase list is gone
  (`decisions/an-open-card-docks-on-the-composer.md`).
* **A picked organism replaces its taxon by equality.** An organism picked on a card takes the
  place of each bound value that equals the requirement's taxon or is an entry under it; no
  word of the quote or the requested value is compared
  (`decisions/an-organism-requirement-holds-a-site-entry.md`).
* **A card note states what the reader read.** The requirement a card answer states is the
  one the message reader read in its note on the question's dimension, and a picked reading
  states its own label; the fold, percentile, significance, data type, record type and
  organism readers of a card answer and their word lists are gone
  (`decisions/an-open-card-docks-on-the-composer.md`).
* **A fold cut is rescaled from the requirement.** A bound number that is a stated fold
  requirement's cut on the other scale binds on the parameter's scale, read from the
  requirement's typed `cut` and `scale`; no code reads a number or a scale from the message
  (`decisions/an-assumed-value-is-recorded-not-narrated.md`).
* **FRAME states a parameter's statistic.** `RequirementLink.statistic` holds the statistic
  the linked parameter's cut is on, and the significance check compares that with the
  stated one; no code reads a statistic from a parameter's name
  (`decisions/a-requirement-carries-a-typed-value-of-its-kind.md`).
* **A named combine is read by the request reader.** `StatedRequest.combines` holds each
  operator a message states and the combine it places as the root or the deepest one;
  `set_structure` and the edit work order compare that with the tree. The operator and
  placing word lists are gone (`decisions/operators-come-from-frames-tree.md`).
* **The orthology shape is a typed result.** An `ortholog` requirement's `result`
  (`orthologs` or `source_genes`) decides a transform or a round trip, and the carry's
  organism is the requirement's entry (`OrthologyRequest.of`). The carry and keep
  wording rules are gone (`wdk/strategist/rules/strategist-mapping.md`).
* **An exact phrase is the requirement's.** A text requirement marked `exact` makes an
  unquoted term that holds its phrase a refusal, at a bind and at the Lead's reads; the
  "asks for the phrase" word list is gone
  (`decisions/an-assumed-value-is-recorded-not-narrated.md`).
* **The reader chooses the organism from the site's list.** The request reader is given the
  organisms the site lists and the taxa of its organism tree, and writes the name the words
  mean. Code binds that name when it is an entry, asks the card over the entries under it
  when it is a taxon, and holds no entry otherwise; no code matches the message's words
  against the list (`organism_reader.named_organisms`, `SiteOrganisms`). A card note binds an
  organism only when it is an entry, and a taxon pick is shown as the taxon an organism
  requirement states (`OrganismTree.named`).
* **A value is stated by a typed requirement it equals.** A bound value is `stated` only when
  a requirement FRAME links to its parameter has a typed value the value equals, compared by
  the requirement check's own grounding (`value_source.stating_requirement`); a property or
  untyped requirement states the value its link names. The word runs, label runs, one-letter
  spellings, quote cuts and one-word default rules over the prose are gone, and so are their
  helpers in `words.py` and `log2_scale.py`. An offered alternative is judged by the
  requirements whose quotes share the reader's span (`decisions/an-assumed-value-is-recorded-not-narrated.md`).
* **A loose text requirement is met through its link.** A text requirement the reader did not
  type as exact is met by the parameter FRAME links; an exact one by the equal text. No word
  of the phrase is read against the bound text (`decisions/a-text-cut-from-a-stated-phrase-is-chosen.md`).
* **A typed EDA cut and typed ids state by equality.** A subset cut is stated by a count
  requirement on its side whose number it equals (`Constraint.bounds`), a typed id list by the
  gene ids the reader named, an analysis cut by a linked requirement its grounding meets, and a
  card's record type by a label equal to the answer.
* **Every entry of a multi-pick is a typed argument.** A variant, a count or a reading's
  search names the multi-pick parameters it runs at every entry in `everyEntryOf`
  (`VariantInput.every_entry_of`); a name that is no multi-pick of the search is refused.
  The "all", "every", "everything" word list is gone.
* **A picked label is not judged by its words.** The measurement of a picked entry whose label
  holds no word of the lookup terms, its caveat and its clause are gone
  (`decisions/a-pick-is-a-choice-from-a-lookup.md`).
* **A named term and a wish for obsolete terms are read by the reader.** `StatedRequest`
  lists the term ids a message types (`named_terms`) and whether it asks for obsolete terms
  (`wants_obsolete_terms`); the thread keeps both for the request. A typeahead entry is no
  new pick, and a same-named subset passes, when the reader named it, and an obsolete pick
  passes when the reader read the wish. No regex searches the messages for the entry or the
  word.
* **The data a step runs on is the site's code.** A dataset category or VDI type grounds a
  data-type requirement by equality with the site's own codes, never by a pattern over its
  words. The unused reading of a parameter's dimension from its name is gone.

* **An open organism is offered from the site's tree.** Words that name no entry are read
  as a taxon of the site's organism tree (`organism_params.site_organism_tree`) or as the
  entries that hold them in order, and the card offers only those organisms; one binds.
  Words that name no organism of the site are not asked, and a pick is not asked when a
  step that links its requirement runs only on organisms it names (`OrganismPick.met_by`).
  The nearest-by-spelling offer and its Decisions lead are gone
  (`decisions/an-organism-requirement-holds-a-site-entry.md`).
* **A choice is read from the reader's alternatives.** The request reader lists each span of
  the latest message that offers values for one setting as alternatives
  (`StatedRequest.alternatives`); the thread keeps them (`offered_alternatives`) and a pick is
  chosen only when such a span names it and another entry the spec does not bind. A change
  from one value to another, two compared sides and a value named as context leave a pick
  stated (`value_choice.with_choice`).
* **A fold direction is read only from words of change.** `stated_fold_change` reads up and
  down from increase, decrease, reduce, induce, repress, up- and down-regulate, higher,
  lower, up and down, and reads none from a size comparison ("or higher", "no lower than",
  "at least", "up to").
* **A tool's own failure stands beside the site's fold.** On a raise, `TakeTheSitesFold`
  takes the fold and raises the tool's exception; a fold that cannot read the site then is
  logged and never raised in its place.
* **One predicate wraps an orthology side.** `OrthologyMapping.wraps` decides the subtree a
  mapping takes, for `reaches` and for the wrap, and `mapped_by_orthology` returns a plan the
  mapping does not reach unchanged.
* **A plan a pass left unfinished is not built.** A framing pass that ends `needs_research`
  marks the plan `unfinished`, so it is not `ready_to_build` and its pending plan says the
  plan is not finished. `FrameResult.decided` makes the pass's one decision of disposition
  and pending plan, and an edit reads it.
* **A recall sweep shows its score.** A stored comparison whose objective is `recall` shows
  the winner's sensitivity.
* **An asked organism holds every binding question to the card.** When the build waits on
  the researcher naming an organism, the questions the turn holds to the card are the
  questions that bind into the plan, the same set a card holds, whichever reason ranks
  first. An organism question that names its requirement binds with or without options
  (`OpenQuestion.binds_into`).
* **An edit pass that is not ready pushes nothing.** An edit pushes only when its pass ends
  `spec_ready` after `FrameResult.decided`; a pass that ends `needs_research` returns the
  plan unapplied (`edit_dispatch.run_edit`).
* **One reach decides an orthology offer.** The card's orthology questions read the reach
  the framing pass held (`StrategyDomainState.orthology_reach`, from
  `organism_params.refreshed_reach`), the source that marks an organism no read tree
  places as unplaced. A site that serves no orthology transform is offered no mapping, and
  a mapping between two strains of one species is asked about as a strain.
* **Each INTERSECT is judged on its own orthology offer.** A cross-organism INTERSECT is
  refused unless that combine has an offer and the site serves the transform; an offer on
  another combine excuses nothing (`validate.unoffered_refusal`).
* **The site's fold lands after every Lead call.** `TakeTheSitesFold` folds the site's
  values onto the turn's specs when a call returns and when it raises; on a raise, the
  call's own exception is the one raised.
* **A card mapping whose side left the plan binds nothing.** A picked orthology mapping
  whose mapped criteria no subtree of the plan holds is refused in words on the card's
  answer, and the spec is left as it is (`OrthologyMapping.reaches`).
* **A read of a running audit is never held as answered.** The audit run and finding reads
  are declared `ToolEffect.WATCHES`: an audit changes them while the run that reads them
  goes on, so they are not in `READ_ONLY_TOOLS`.

* **An experiment side reaches its sibling strain through orthology.** The draft is
  derived at every write: when an INTERSECT input runs on an experiment of a strain the
  other inputs do not run on, of the same species (`species_of`), and no parameter moves
  it, the draft puts that input under the site's orthology transform, marked `carried`;
  a carried transform the draft no longer needs leaves it
  (`organism_remedy.carried_by_orthology`, applied in `AgentToolState`). The site's
  organism tree and transform sheet are read once per change that joins two organisms by
  name (`organism_params.refreshed_reach`). The transform's reason, the facts line of its
  step, says the genes come from the experiment's strain.
* **An INTERSECT of two species asks which side to map.** An experiment of another species
  is asked on the card with its orthology mapping recommended or the experiment left out;
  two inputs of two organisms are asked which way to map (`orthology_questions`). The
  picked mapping is built from the card's sheet, and the build waits on the answer. A site
  that serves no orthology transform refuses the tree as before. FRAME's instructions no
  longer ask the model to offer the transform.
* **A named organism is never left open by the request.** A `request_leaves_it_open`
  report on an organism requirement that holds a site entry is read as nothing, in every
  reader of the reports.
* **A hydrated criterion has a sheet.** `site_set_params_dropped` refuses a criterion whose
  search no sheet was read for, since its caller refuses an unread sheet first.
* **A choice among named entries is judged over the whole spec.** A value is chosen when
  one request message names two or more entries of its parameter's vocabulary, the value
  among them, and the spec binds fewer of them than that message names; otherwise it keeps
  the source it has on its own. The message is the latest one that names a stated value,
  and the latest request message for a defaulted one, so an entry an earlier message named
  is no alternative. The entries come from the same label matcher that states a value
  (`value_choice.entries_named`), read inside the spans the request reader read as
  alternatives. `BoundValue.choice` holds
  the named entries, the value's own source and the model's reason. Each time a criterion
  is set or dropped the draft reads the spec's words once from every value's own source and
  judges every criterion against them (`value_choice.spec_judged`), so the source does not
  depend on the order of the criteria.
* **A typed fold change keeps the direction its words state.** `stated_fold_change` reads
  the words of change beside the fold; the replaced
  requirement's direction holds only when the words name none, and words that name both
  directions state no fold.
* **Each unmet requirement takes its own refusal key.** A requirement with no number is
  keyed by its own id, so the refusal ledger counts each one apart.
* **An unmeasured sweep setting never ranks.** A sweep trial keeps only the controls it was
  given, filed by whether the setting returned them; its metrics are
  `metrics_from_control_result`'s, so a setting that returns no control has no precision, F1
  or MCC. `SweepResult` ranks its settings through `ranked_winner`, the one rule a scored
  comparison uses: by the objective where any setting measures it, else by sensitivity, and
  the summary names why the objective was not measured.
* **Every tool declares whether it writes.** `TOOL_EFFECTS` (`ai/agents/tool_vocabulary.py`)
  names each tool an agent offers as a read, a write or a build. `READ_ONLY_TOOLS` (the
  repetition guard, `ReadOnce`, the refusal memory and an unparsed site reply) and
  `BUILDING_TOOLS` (the intent gate) are read from it, so a catalog listing, a record lookup,
  a subset preview or an audit read whose reply does not parse is reported as a read.
* **A same-named subset is refused from every source.** The groups of entries that share a
  name come from the lookups of the parameter and from the vocabulary its definition carries,
  together. A single pick of one entry of a group the request does not name asks which one.
* **The portal route is carried by the code.** FRAME's refusal of an organism only the
  portal reaches says that the reply sends the researcher there; neither the refusal nor the
  FRAME prompt asks the model to copy the sentence, which reaches the Lead as
  `FrameResult.route`.
* **An unmet requirement status is named once.** `ConstraintStatus.unmet` (substituted or
  ungroundable) is read by `GroundedConstraint.blocks` and by the site check of a grounded
  requirement.
* **The gates and the ledger ground a requirement on the same evidence.** The build and
  edit gates, the ledger, the reply contract and VERIFY ground the thread's requirements
  through `derive.grounded_requirements` on the thread's `DataMarks`, which now also hold
  each profile search's species tree and the organism trees; `profile_trees` is gone
  (`decisions/an-unlinked-requirement-is-not-verified-and-never-blocks.md`).
* **Typed card words state a value on any dimension its reader reads.** On a dimension of
  one value, words in which the dimension's reader reads exactly one value state the
  requirement and replace the ones the card names: an organism entry, a fold, a data type,
  a share or a percentile rank (`stated_percentile`), a significance cut
  (`stated_significance`) and a record class the site lists, matched on its display name;
  other words state none (`decisions/an-open-card-docks-on-the-composer.md`).
* **A broader organism is read on the site's tree.** A step that links an organism
  requirement selects a broader node when the organisms under it strictly contain the
  entry's; no name is compared, and a step that does not link it is not read
  (`decisions/an-organism-requirement-holds-a-site-entry.md`).
* **An unread published sheet is refused like an unread vocabulary.**
  `sheet_params_for_searches` names each search it did not read, and both readers
  (`stated_spec_of`, the replay's reading) refuse it through `read_or_refuse`;
  `sheets_under_their_parents` reads every step's sheet, none left out. A separation
  report names each sheet the site did not answer (`sheets_not_read`) in its summary.
* **An upload's mark is keyed by the upload.** `DataMarks.uploads` holds each upload's
  type by the id a criterion binds, and `upload_params` the parameter each user-dataset
  search picks it in, so a criterion reads its mark by its value and a fold that moves
  the value onto the step keeps it.

* **One build blocker.** Whether a plan can be built is one typed reason on the thread's
  state, and the build, the edit push, the pin, the ledger, the turn contract and the
  pending plan all read it; each refusal is chosen by its kind
  (`decisions/build-retry-must-be-actionable.md`).
* **Only a question that changes what the build writes holds it.** A save offer, a cut
  card on a criterion waiting for its analysis and a question the Lead asked in prose
  hold no build; a later framing pass settles the questions an earlier pass asked.
* **An undo says what it withdrew.** A withdrawn plan that waited on an answer and one no
  push applied are told apart (`decisions/an-edit-is-a-delta-not-a-rebuild.md`).
* **The pending plan is the diff, not a sub-agent's prose.** The plan the Lead reads names
  each criterion the plan and the strategy disagree on, with both values; no FRAME note
  reaches the Lead.
* **FRAME's result carries no free text.** The `notes` field and every instruction
  that asked for it are gone; the runtime shows defaults, the portal's sentence and
  the plan from data (`decisions/a-pass-names-a-requirement-by-its-number.md`).
* **A question asked twice keeps who asked it.** The Lead's copy of a framing pass's
  question, which names the dimension, replaces the pass's record and still holds the
  build (`OpenQuestion.restated_by`).
* **Rendering the Lead's instructions writes nothing.** The site's fold is played onto the
  turn's specs when each call of the Lead returns
  (`decisions/a-turn-reads-the-strategy-once-between-writes.md`).
* **A build waits on the card.** A plan is ready to build only when the thread holds no
  open question, so a drop offer FRAME leaves on the card is asked before the build and
  never built past (`decisions/build-retry-must-be-actionable.md`).
* **An unmet requirement's refusal ends on the words the reply says.** The instruction to
  apply it with `edit_strategy` comes first, so a reply that copies the quoted words
  carries no tool name.
* **An undo withdraws the change the researcher was shown last.** Over a plan that waits
  on a card's answer, an undo puts the plan back to the spec the strategy answers to and
  pushes nothing, instead of reverting the change committed before it
  (`decisions/an-edit-is-a-delta-not-a-rebuild.md`).
* **A recording reaches QA through a proxy inside the network.** `WIRE_UPSTREAM` names an
  HTTP proxy inside the VEuPathDB network; the record overlay hands it to `wdk-wire`
  (veupathdb-py 0.9.0b21, `serve --upstream`) and to the refresh, so `catalogs`, `record`
  and `refresh` run from a host outside it (`decisions/e2e-replays-recorded-wdk.md`).

## 2026-11-25

* **No e2e run reaches a live site.** `docker-compose.e2e.yml` now holds the wdk-wire
  proxy and the fence, so there is no e2e stack that calls QA directly, and its proxy
  always replays; `docker-compose.e2e-wire.yml` is gone. `yarn test:e2e` runs
  `scripts/e2e-wire.sh replay`, global setup names the command when no wdk-wire answers,
  the record overlay needs the directory `scripts/e2e-wire.sh` names, `catalogs` builds
  through a recording proxy that writes nowhere it keeps, and the EDA subset write in
  `eda-branching` goes through the proxy (`decisions/e2e-replays-recorded-wdk.md`).

* **A turn reads the strategy once between writes.** veupathdb-py 0.9.0b20 and veupathdb-mcp
  0.9.0b28. `researcher_search_turn` opens `turn_reads`, so a strategy read, a step report and
  a search context read are sent once until the turn writes; the commit's reconcile read and
  the release of an abandoned mint read fresh. The site client keeps search definitions and
  record types for an hour (one store per process, 64 MiB), and
  `search_definitions_read_once` is gone from the
  request middleware, the job context and the audit job
  (`decisions/a-turn-reads-the-strategy-once-between-writes.md`).
* **A commit writes only the settings the turn moved.** The planner compares each step with
  the plan the commit started from and with what WDK holds, and writes a setting only when
  both differ; a step whose last write did not land is compared with WDK alone. A rename no
  longer writes a step back over a value set on the website, and a search-config PUT states
  the weight and the filters only when the turn moved them. The clone of a saved strategy
  and the import read fresh, and `TurnCounts` keeps no count of its own. The commit takes
  onto the graph every value the site holds that it did not move, with the turn-start fold,
  so a website edit made during the turn is shown, checked and kept; a commit whose read
  failed restores the graph it started from. Every write path plays the values the
  commit's read took from the site onto the turn's specs (`take_the_sites_fold`), so a
  later spec build keeps them; the turn keeps what each fold replaced, a commit that
  restates it moves nothing, and the specs take the folds each time the Lead's
  instructions are rendered. A hidden default the validation adds is not stored in the plan, so a rebuild
  writes no step and a website value of it stays. A build whose read failed reports every step not built,
  and one rule (`turn_moved`, on `same_param_value`) names what the turn moved for the
  fold and the planner.

## 2026-11-24

* **The e2e tier replays recorded WDK.** The wdk-wire proxy (`deploy/wdk-wire/`,
  `docker-compose.e2e-wire.yml`) answers the stack from `apps/web/e2e/wire/` and refuses
  any request it holds no recording for with a 418; each test signs its own ES512 token
  and is its own Strategist user; `scripts/e2e-wire.sh` replays, records and refreshes;
  `scripts/check-wire-recordings.mjs` holds the tree redacted and under 40 MB. The account
  lock and the `@whole-account` tag are gone, a local run takes 4 workers, and CI runs 4
  shards with no secret, still behind `E2E_ENABLED` until the first recordings land
  (`decisions/e2e-replays-recorded-wdk.md`).

* **Five rules that had copies have one home.** A thread with no study open
  (`_eda_open.open_analysis`) and a dataset the catalog lacks (`_eda_open.dataset_study`); a
  requirement number the list lacks (`requirement_reports.unlisted_numbers_sentence`); an
  expression handle no expression stands for (`expression_handles.unheld_sentence`, read
  through `AgentToolState.held_expressions`); a search that runs on an input step
  (`record_classes.takes_an_input_step`) and the node a criterion takes
  (`Criterion.node_kind`). A read-only count reads a phrase every message of the request
  asks for, as FRAME does. A test per rule holds its sentence or attribute to one module.

* **Prompt lines the code enforces are gone.** Fifteen lines or clauses of the FRAME,
  Lead, BUILD, VERIFY, Explore and base instructions restated a refusal the code makes or a
  tool the agent does not hold; each owner's test still runs.

* **Take veupathdb-mcp 0.9.0b27.** It deletes `read_radio_readings`, `radio_readings` and
  `RadioReadings`, which nothing read; the binding test no longer names the reader.

* **One step that links two organism requirements passes each.** On a linked step, a
  requirement's organism check allows its own entry and the entries of every other organism
  requirement that step links, so GenesByGoTerm on 3D7 and P01 (150 and 250 records) passes both.

* **A profile's genomes are derived when grounding needs them, never stored.**
  `Criterion.phyletic_genomes` is gone (and from the spec). Grounding decodes a phylogenetic
  profile step's own `included_species` codes through the search's phyletic tree, which the
  build and the edit read with `profile_trees`; an adopted offer's pattern step is judged like a
  FRAME bind, and one whose tree was not read leaves the ortholog requirement not verified.

* **A phylogenetic profile meets an ortholog requirement through its included species.** When
  it binds, a step's `included_species` codes are decoded through the search's own phyletic tree
  (`phyletic_tree_for_search`, the library's reader) into `Criterion.phyletic_genomes`; an unlinked
  ortholog requirement is met when those genomes hold every organism it asks. The step's organism
  parameter, which names the seed's organism, no longer counts.

* **A typed organism the organism reader resolves is a named replacement.** On the organism
  dimension a card answer's words replace the stated organism when the organism reader
  (`organism_reader.site_entry`, the gate's own matcher) resolves them to exactly one site entry;
  words it resolves to none or several replace nothing. "Plasmodium falciparum 7G8" replaces
  3D7; "Plasmodium falciparum" and "proceed with defaults" keep it.

* **A card question on a criterion answers only that criterion's requirements of its dimension.**
  `recommended_drops` resolves a criterion id to the requirements it links whose kind is the
  question's dimension, so a percentile question on a step that also links the organism may
  recommend a cutoff; the ortholog question on the x5 transform is still refused.

* **Free words never replace a stated value.** The word reader (`answer_values.stated_value`)
  is deleted. On a dimension of one value a card answer's typed words or note state no
  requirement and retire none; only a structured pick whose effect replaces the requirement
  does, and the words reach the Lead and FRAME as the answer. "proceed with defaults" keeps
  3D7 and "top 5 percent" with no parsing.

* **An unlinked ortholog requirement is met by any step that reaches its organisms.** A transform
  or a phyletic-pattern step whose organisms hold every asked organism meets it, with the stated
  synteny on a transform; the targets of all transforms are no longer pooled, so two ortholog
  steps each meet their own requirement.

* **An organism requirement is judged on its own branch.** The verdict reads the step that links
  it alone against the entry; an unlinked one needs records of the entry in the result and
  every record of an organism some requirement names (`OrganismAsked`), so a UNION of two asked
  strains and a strain with its orthologs in another species pass.

* **A held repeat that ends a loop leads with the warning.** The guard's loop words come first
  in a held repeat's refusal, so the step summary keeps them ahead of an answer carried again.

* **A broader organism never meets a stated entry.** When no step selects a stated organism
  entry and a step selects a node above it, grounding marks the requirement `substituted`
  (blocking), and the organism check reads the result's rows against the requirement's own
  entry: the n4 species binding for a 3D7 requirement fails with "165 of the 174 records ...
  hold organisms the requirement does not name". The decision
  `an-organism-requirement-holds-a-site-entry.md` is reopened on that evidence.

* **The newest message's operator wins only above the floor.** A newest reading below
  `decisions_operator_min_confidence` no longer stands over a confident reading of the thread,
  so the card is asked; a confident one (dry-c's "flip the last combine ... to a UNION" read
  as union above the floor) still asks nothing.

* **An answer that names no value keeps the stated value, on every dimension of one value.** A
  card answer on a percentile, fold change, significance, data type, organism, record type or
  comparator dimension becomes a requirement only when its words name a value of that kind
  (`answer_values.stated_value`: a share, a cut, a bound, RNA-Seq or microarray; a site entry for
  an organism). "proceed with defaults" therefore replaces no stated "top 5 percent", as it no
  longer replaced 3D7.

* **A card recommends no option whose pick retires or replaces a stated requirement.**
  `CardQuestion.recommended_drops` refuses a recommended drop option, and a recommended option
  other than the keep option on a question that replaces the requirement (`replaces`), names it,
  or names a criterion that answers it. A question that changes no requirement may recommend.

* **A requirement blocks only when the steps' values show it unmet.** The no-step block and the
  reply contract read one predicate, `GroundedConstraint.blocks` (a hard requirement the
  researcher stated, grounded `substituted` or `ungroundable`); `is_blocking` and
  `met_by_no_step` are gone. A missing link no longer blocks: an ortholog requirement no
  criterion links is judged by every transform's target organisms and `isSyntenic`, so an
  adopted separation offer that states the signal peptide builds and answers, and the x5
  transform with `isSyntenic=no` is still refused.

* **The Lead reads how a repeat answers.** Its record rule says a read sent again runs nothing
  and costs nothing, names the call while its answer is shown and carries it once it is not.

* **A check keeps no repeat rule of its own.** `read_sampled_gene_record` no longer refuses a
  gene it read with "its answer is above"; `ReadOnce` holds the identical read, and the same
  gene read for another ortholog organism runs and counts once toward the check's records.

* **A held repeat spends no call cap and is the one loop rule.** `ReadOnce` is a capability of
  the agent, outside the run's repetition guard, so a repeat it holds never reaches the guard's
  per-tool cap; it joins the guard's identical-arguments streak through `check_repeat`, which
  warns on the third identical call and stops the run on a later repeat.

* **Take assistant-core 0.9.0b7.** `ToolRepetitionGuard.check_repeat` counts a repeat the host
  holds in the guard's identical-arguments streak without spending a call cap.

* **A held repeat judges elision by the next request.** `ReadOnce` runs the elision and the
  compaction over the history that holds the current response's calls, which is what the next
  request shows, so a repeat whose first answer that request digests carries the answer again
  instead of pointing at a digest.

* **A held read is released by any write of the turn.** The repeat rule moved from a toolset
  wrapper to `ReadOnce`, a capability of every agent of the turn, which sees calls of every
  toolset. A call outside the reads, by any agent, counts one write on `TurnMarkers.writes`,
  and a read is held only while that count is unchanged; an EDA export from another toolset no
  longer leaves the pre-export strategy read held.

* **A stated requirement no step meets blocks the build and the answer.**
  `requirement_coverage.requirements_no_step_meets` refuses a build and an edit, as
  `Problems` keyed `unmet_requirement`, while a hard requirement the researcher stated is
  ungroundable or stated by no step, and `is_blocking` counts it, so a reply that ends the
  turn complete over it is refused and must say "The requirement '<words>' is not met by any
  step." A dropped requirement has left the ledger and blocks nothing. The transform that
  answered no requirement while it bound `isSyntenic=no` against the stated syntenic
  orthologs is now refused before it is written.

* **A card offers dropping a stated requirement and never recommends it.** `consult_can_ask`
  refuses a card whose recommended option is the "Drop <requirement>" option of a hard
  requirement the researcher stated, or any recommended option but "Keep <requirement>" on a
  question about that requirement (`CardQuestion.recommended_drops`). The drop is offered by
  that label, which binds the withdrawal, so a picked drop leaves the ledger. A Lead card that
  recommended "Use all orthologs in Toxoplasma gondii ME49" over the stated syntenic
  orthologs is refused.

* **A repeated read runs once while nothing changes, and is never starved.** `ReadOnceToolset`
  wraps the Lead, Explore, a framing pass, a build pass and a check, and holds every read of
  `READ_ONLY_TOOLS` with its answer until a call outside the reads runs (record reads, and a
  check's strategy reads, for the run). A repeat with the same arguments runs nothing and is
  not counted in the call budget; it names the earlier call while the model still sees that
  answer, and carries the answer again once the history elided it. In the 76-call Explore turn
  that stopped at the 80-call budget, all 14 repeats were of elided results, and so were the
  overviews before each of the five `parameter_id "x"` reads that listed a search's
  parameters. The framing tools' own "already read" notices for an overview and a parameter
  read are gone.

* **Take veupathdb-mcp 0.9.0b26 and assistant-core 0.9.0b6.** `read_radio_readings` marks a
  reading the site never narrows with `not_narrowed` and raises the site's refusal when the
  narrowing read failed, as `read_parameter_options` does. An elided tool result no longer
  says "do not fetch again", and `is_elided` tells a digest from a whole result.

* **An answer that names no organism keeps the stated one.** A card answer on the organism
  dimension becomes a requirement only when its words name one organism of the site
  (`organism_reader.site_entry`), and then it holds that entry as its value. Words that name
  none, such as "proceed with defaults", record no requirement, so the researcher's hard
  "Plasmodium falciparum 3D7" stays the organism requirement instead of being replaced by
  the words and then bound as the species node. The words still reach the Lead as the
  answer.

* **The operator the current message states is the one read.** The operator reader keeps the
  newest message's reading whenever that message names an operator for the combine, at any
  confidence: below the floor it is `unsure` and asks nothing. The thread's older words are
  read only when the newest message names no operator, so "flip the last combine to a UNION"
  is never asked back as "Your words read as ... both ...".

* **Nothing unknown becomes a default.** The decision
  `decisions/nothing-unknown-becomes-a-default.md` records cause G's rules G1-G5 (a typed
  `Unread` on a service read, an absence only over a catalog read, `stated` only through
  `value_source()`, same-named entries as one name, an unparsed site reply as a site failure),
  names G6 as the runtime check, states what the fail-open gate reaches, and lists the
  alternatives rejected.

* **The pinned strategy names what the site refused, whole.** A step's push error and its
  first validation error were cut at 60 characters, which ended inside the parameter name of a
  refusal such as "PlasmoDB did not take the strategy's steps: Parameter 'organism' does not
  accept ...", so the building pass read no value to fix. Both render whole, and a step's
  validation lists every message WDK sent, each one WDK keys by a parameter as
  `<parameter>: <message>` (for example `organism: Invalid value 'Nope'.`). Of the other fixed
  cuts in `ai/`, each shortens a label beside an id or a value printed whole, a trace or a log
  field, and stays.

* **An export names its place and its cut as typed arguments.** `create_eda_step` takes one
  `placement`, a union by `kind` (`criterion`, `into_slot`, `replace`, `beside_root`; unset adds
  a new root), and one `volcano` that holds both thresholds and the direction. Pydantic refuses
  a second place, a slot without its combine and a threshold alone before the body runs, and
  the refusal is charged per key like every argument shape; the body checks that read the
  arguments are gone.

* **A step of the strategy has one definition.** Every tool that names a step, by its id or by
  its WDK id, refuses one the strategy does not hold through `_step_read.held_step` or
  `held_wdk_step`, and the graph operations through `_graph_edit._require`, all in the one
  sentence `session.not_a_step` writes, which lists the steps the strategy holds. So an
  `apply_operations` batch and an export into a slot of no held step name the steps there are.
  Two tools stay outside: `get_estimated_size`, which counts a step of an imported strategy, and
  `run_control_tests_on_step`, whose worker reads the step from the account. A step edit no
  longer answers a missing step with an error payload, a download names a step of this
  strategy only, and a sweep is refused on a strategy with no built step. A plan departure is turned into its refusal by one `departures_refused`, and
  `apply_operations` states a batch of one operation at least on its argument type.

* **A step whose sheet under its own parents was not read is refused.**
  `sheets_under_their_parents` gives `Unread` for it, and both readers (`stated_spec_of`,
  the replay's reading) refuse through `read_or_refuse` with the site's reason; the
  published sheet never stands in for the vocabulary under moved parents. A narrowing
  the site refuses reaches that refusal: veupathdb-mcp 0.9.0b24 returns `NotNarrowed`
  instead of the static view, and `_sheet_under` reads through
  `wdk_fetch_under_parents_at`, which raises it. From 0.9.0b25 a site that did not answer
  (`NarrowingFailed`) and a pair WDK never narrows (`NarrowingUnsupported`, organism with a
  phyletic pattern, not sent) are two types; options read from the published view carry
  `not_narrowed`, which `get_parameter_options` states. `site_words` drops httpx's
  "for url ... For more information check" text and keeps the status and the reason.

* **A turn's snapshot is named when it is written.** The turn's assistant message id rides
  every strategy snapshot the turn writes (`writes_named_by`, `THE_TURNS_MESSAGE`), so no
  separate naming step can fail after the reply and leave an undo to skip the turn. An undo
  returns to the last snapshot before the change that reached the current tree, a turn
  taken whole and a canvas write as its own change (`before_the_last_change`); the Lead's
  last-change fact reads the same function.

* **Fail-opens the batch-2 review and the allowlist audit found.** A read-back that does not
  parse, an analysis stamp, a turn-start site read, a site tree or added steps that do not
  decode, and a vocabulary under moved parents are each `Unread` with a reason the briefing,
  the build outcome or the card states, never "nothing moved". A ranking the site did not sort
  is the root's failure. A name the site refused is said in the rename's answer; a saved mark,
  a site delete and a card answer that do not land refuse the request. The fail-open gate keys
  a handler by `path:function:caught:default` and reaches nested, keyword and helper-log
  shapes; every allowlisted handler was driven by a test or a probe, and 56 of its 105 lines
  name the test. Only a `StatedSource` binds a stated value (`bind_values`,
  `criterion_restated`), and a pending plan reaches the Lead only as `rendered`.

* **The gates of cause G.** `scripts/check_fail_open.py` (pre-commit `fail-open-api`, CI
  "Check that no handler fails open") fails an `except` handler in `ai/`, `services/` or
  `domain/` that returns, assigns or passes an empty value, ends in `pass` or `continue`,
  or only logs, unless `scripts/fail-open-allowed.txt` lists it by
  `path:function:ordinal` with its reason; 111 handlers are listed, the memory index's
  timeout was fixed instead (the briefing says the other memories were not counted). A test
  holds every construction of a stated value source to `value_source.py` (the
  `StatedSource` mint) and `stated_source.py` (its fields), and a type test holds every
  result the Lead reads from a dispatch to no stored `summary: str`.

* **VERIFY compares what the push sent, and an unread write is said.** VERIFY's `bound_values`
  compared the spec's `organism: ["Plasmodium"]` with the 61 leaves the push sent for that
  countOnlyLeaves parent and failed a correct step. `held_values.values_the_site_holds_otherwise`
  compares the leaves the push sends (`as_tree_leaves` over the catalog's definition, read only
  for a multi-pick), returns `Unread` when the definition or the site's values were not read or
  decode only to their wire text (`unchecked`, `site_unanswered`), and calls a bound name the
  site holds no value for a difference. The site read's take is unchanged. A recovery whose
  commit failed names "the strategy was not re-read after the recovery" on its outcome, and a
  write whose read-back failed names it (`WDKSyncState.strategy_not_read`, `BuildOutcome.not_read`,
  "- not read back" in the ledger). A stored plan whose tree does not load refuses the thread
  (`STRATEGY_AST_CORRUPT`), `parse_strategy_ast` returns `Unread` for a tree that does not
  validate, so an adopted snapshot that does not parse is refused rather than clearing the
  thread, and a failed strategy write raises `STRATEGY_NOT_SAVED` to the turn.

* **An edit that asks says nothing was applied.** An edit that ended on a question returned
  FRAME's draft as its `summary`, a past-tense account of a plan no push wrote, and the Lead
  told the researcher the kinase step ran on GT1 while the tree kept ME49 and 11 genes.
  `EditDelta.summary` is computed: "Nothing was applied: the strategy is unchanged." on
  `needs_user` and `unbound`, empty on an applied edit, whose change the diff and the facts
  part carry; a validator refuses an operation or a diff on an edit that applied nothing.
  FRAME writes `notes`, which the Lead reads only as a `PendingPlan` (`domain/pending_plan.py`)
  that renders "Not applied, waiting on your answer:" or "Not applied until the strategy is
  built:". The site route is its own `route`, a stopped pass is a `pass_stopped` gap, an
  unbound edit names its `refusal`, and `VerificationStopped.summary` is computed from its stop.
* **A variant comparison states no count a partial read cannot give.** A variant whose
  result passes `READ_CAP` (50,000) is read to the cap: its shared counts are lower bounds
  with no Jaccard, its unique count is a lower bound, and every other variant's unique
  count and genes are not given (`readCap`, `sharedAtLeast`, `uniqueAtLeast`).

* **A worker run keeps the pinned model.** `--model` (evals) and `--model-all` (the
  debugger) combine with `--via-worker`: the pin rides the chat-turn job and every durable
  call, so a run with durable tools holds every role on one model.

* **A strain missing a word of its entry names that entry.** The organism reader binds the
  one entry that holds every stated word in order ("Trypanosoma brucei TREU927" names
  Trypanosoma brucei brucei TREU927); words two entries hold still go to the card.

* **An edit keeps the values it did not state.** A commit sends a value the edit did not
  move in the form WDK holds it, and the plan keeps its own typed value; before, an
  organism edit stored a step's other values as the site's wire text.

* **One commit path, measured after.** On the stateful fake of the before measurement, 0 of
  84 path and field cells are red (27 before), and the canvas undo keeps a step's weight,
  filters, analyses and expansion. WDK-MAP-011 states that every step and tree write goes
  through `commit_tree`, held by the test that lists each caller of a WDK write.

* **Strategist takes veupathdb-py 0.9.0b17 and veupathdb-mcp 0.9.0b22.** They carry the one
  step settings model, filters on the step write, the strategy read of weight, filters and
  colocation, and a strategy read that states no saved-strategy id; with them come
  0.9.0b16's same-named vocabulary groups and the client pin of 0.9.0b21.

* **The tree tells same-named entries apart (veupathdb-py 0.9.0b18, veupathdb-mcp
  0.9.0b23).** A lookup over a tree groups entries by name and place, so "female
  gametocytes" with Pf3D7 named binds the Pf3D7 assay alone; the e1 InterPro pair is still
  one name. A multi-pick no lookup read is grouped from its whole vocabulary. `WDKModel` is
  read from `veupathdb.wdk`. An expression read the site refused (400, 401, 403) is not
  read, with its reason; only a 404 means the site serves no report.

* **An unmeasured metric is never a number.** A ratio whose denominator is empty is an
  `Unread` naming the controls it lacks (`compute_metrics`), and a ratio that counts false
  positives needs negative controls. The scored table shows "not measured", the comparison
  ranks by its objective only where it is measured, else by recall and says so, and the
  table's objective is the metric it ranked by. `ExperimentMetrics.total_results` and
  `LeadRunCapture.new_messages`, which nothing read, are deleted.

* **A choice is among one parameter's entries.** "Compare Pf3D7 versus PvP01" bound one
  organism per criterion and showed each as Strategist's choice. An entry another criterion
  of the spec binds on the same parameter (`taken_elsewhere`), or one named only inside a
  bound or taken entry's name, is no untaken alternative; FRAME judges the criteria of the
  same search again when a binding takes the other side. "and/or" and "(or X)" join an
  alternative as "or" does.

* **The sweep's open rows are settled by a test each.** A card pick on a criterion whose
  sheet the site did not answer bound the InterPro term as a bare string under no label; it
  is now refused with the site's words (`parameters_of_searches` holds an `Unread` per
  search). A card pick of an expression handle the thread no longer holds is refused by name
  instead of leaving the spec as it was. An unanswered record-type list keeps
  `build_phyletic_expression` offered, so its call fails with the site's words instead of
  the tool vanishing. A pick taken from a read states its count on the type. Rows whose
  abstention is the honest answer are pinned: an unanswered read never drops a verdict, an
  unread organism mark or list refuses no INTERSECT, an unread analysis kind stays a pending
  check, and an unanswered Decisions call keeps the local ranking.

* **Unread is said, never defaulted (the sweep's rows outside A+B).** A sweep with no
  negative controls scored false positives as 0 and precision as 1.0; it now measures neither,
  ranks by recall, and its summary says "no negative controls: false positives not measured"
  (`SweepResult.ranked_by`). A scored comparison's objective is a `Literal` of the metrics it
  ranks by, and its summary quotes that metric. A refused tunable-parameter read, a failed
  membership re-read, the researcher's datasets VDI did not list, and an expression summary
  the site did not answer are each an `Unread` with its reason, said where the read is shown;
  a site that serves no expression report still holds no summary. `search_example_plans`
  no longer swallows a site failure. An index outage says "other sites not read" and "record
  columns not read". A memory timeout adds one line to the turn briefing. An unread result
  count is `None`, never 0.

* **The runtime checks a changed strategy, then the Lead answers once.** The "nothing
  verified the result" refusal fired in 25 of 58 recorded turns, and e2's second answer
  passed with a made-up `unverifiedReason` while `verify_strategy` was offered. When the
  Lead answers a turn that changed the strategy and dispatched no check, the Lead node now
  appends a `verify_strategy` call to the run and resumes the Lead once from it, so the
  check streams, parks and resumes as the Lead's own call. `unverified_reason`, the
  `unverified_build` rule, its message, its `Check` key and `verification_pending` are
  deleted. VERIFY adds a `records_read` check: unchecked with `site_unanswered` when every
  record read it tried got no answer (diag-vaccine run5 t1), `no_check` when it read none.
  The chat debugger writes `timing.json` for every run.

* **A WDK reply that does not parse fails the call.** A tool body that validated a site
  reply missing a required field raised a pydantic `ValidationError`, which pydantic-ai
  turned into a corrective retry labelled "Sent with arguments the tool does not accept".
  `SiteReadFailures` now fails such a call on every tool, naming the reply model, and
  FRAME, BUILD and VERIFY carry it beside the Lead, Explore and the auditor. A model built
  from the call's arguments keeps its retry.

* **A mark that was not read is not a negative.** b1 framed a Pexel list and an 80th
  percentile on the Newbold blood-stage RNA-Seq search, and FRAME's card asked "No search on
  this site states 'RNA-Seq evidence'. Drop it from the request?" because the marks were last
  read for the spec the turn started with. `DataMarks.read_for` holds the searches the marks
  were read for; `run_on` returns `Unread` for any other search and for a search or study
  whose catalog read failed, and `_ground_data_type` maps `Unread` to not verified, never
  ungroundable. `run_frame` re-reads the marks for the spec it wrote before the card, and
  VERIFY reads them through the same `read_data_marks`.

## 2026-11-23

* **The review fixes of the one step model.** A one-sided join nested on its kept side
  (`MINUS(c_0, MINUS(c_1, c_2))` for "c_0 minus c_1 minus c_2") departs from the spec: the
  join's first criterion must reach the kept side. A card option's value is a typed list of
  terms or one value as written (`SetValues.params`), so a term that starts with a bracket,
  such as `[Candida] auris`, is one organism on FRAME's card, in the Lead's option check and
  through a consulted organism. veupathdb-mcp reads no saved-strategy id from WDK, and one
  list (`SITE_HELD_SETTINGS`) names the settings WDK holds for the commit and the site read,
  so a group the site left alone keeps the saved strategy it expands. A weight renders
  before a search is chosen (the pinned plan, the ledger and the picked plan use
  `criterion_settings`). The briefing names a rewire among steps both trees hold beside any
  edit. An unreadable site tree takes nothing. One `OWN_LINES` set is in
  `step_settings_text`, and `stated_text` takes no cut.

* **Every view renders the one step model.** `step_settings_text` renders a step's settings
  other than its search and values (operator, colocation, filters, weight, expansion), and a
  change to one. The turn briefing names every setting an outside edit moved (`StepChange.settings`
  from `StepSettings.changed`), and "the combinations changed" when only the shape moved; the
  pinned plan, the ledger and a case row name each criterion's settings, and the structure line
  names a colocation. The site read takes every setting the site moved through the same
  comparison, a colocation included; a filter WDK added on its own is not taken. A value is cut
  by one rule beside `stated_text` (`cut_stated`). A consult answer that names an organism
  rebinds every criterion whose organism value names the asked words, through the card binding.

* **The canvas keeps every setting through undo and redo.** `serializeStrategyAst` carries
  each step's weight, filters, analyses and saved-strategy expansion into the plan an undo
  or a redo replays, and the optimistic replace shows them on the canvas until the server
  answers. The serializer copies every key a step view and a plan node share (`CARRIED_SETTINGS`,
  checked by the compiler and by a vitest against the generated schemas). The step views it
  reads (`graph/__fixtures__/weighted-plan.json`) are `step_response`'s, pinned by a Python test,
  and the matrix row P1 undo replay replays the serializer's output for each filter state the
  row writes (`undo-plan.json`).

* **The test fakes hold what they were written.** The double that answered every commit's
  read with the tree before the edit is gone. One fake WDK (`tests/_support/holding_wdk.py`,
  `RecordingWDK` beside it) holds every step and strategy a test writes and serves them back
  to the real read; a test that needs WDK to hold something else seeds it (`holds`,
  `holds_the_strategy`). Moving the fakes onto it found two read gaps, both fixed: a combine
  read outside the live tree read as a search and was recreated (veupathdb-mcp
  `settings_on_the_wire`, `runs_a_combine`), and a group name the plan changed was never
  written because the held name was taken from the plan.

* **An unstated colocation takes the site's defaults.** `ColocationParams` defaults are the
  site's span defaults (veupathdb-py WDK-STEP-011), `SPAN_LOGIC_DEFAULTS` is gone, the web
  editor parses the generated schema's defaults, and a stored COLOCATE node without
  parameters loads on them.

* **One step view.** `StepResponse` is the step's settings (`StepSettings`: search, parameters,
  operator, colocation, filters, weight, expansion) plus its view fields, built by one function,
  `step_response`, for the chat snapshot, the REST load, the strategy read and the live read. A
  step states its own record class, else the strategy's. The live read lists the same view with
  the root named once (`rootStepId`), its parameters shown as stated values.

* **The plan carries a colocation.** A COLOCATE node of the spec's structure states its
  `colocationParams`, and only a COLOCATE node does (`StructureNode`). The build, an edit that
  rebuilds or adds a combine, the stated-steps projection and the hydration of a strategy all
  carry them, so an edit from a UNION to a colocation is applied instead of rolled back. A
  colocated pick on the operator card, and a colocation FRAME or an edit states in part, take
  the defaults `GenesBySpanLogic` shows on the site, which are `ColocationParams`'s own field
  defaults (veupathdb-py WDK-STEP-011: exact regions, no offsets), with output on the first
  input because the site's output has no default.

* **A criterion keeps its id through a build.** `build_step_tree` returns the step tree and
  mints every leaf and transform under its criterion's id (`node_for`, now in
  `spec_tree.py`), and a saved reference's cloned root under its criterion's id, so a build
  re-keys nothing: `renumber_criteria`, `SpecTree` and `restate_every_record` are gone, and an
  operator reading the build carried is still held after it. An EDA export into a waiting
  criterion is made under that criterion's id and binds it in place. A mirrored join with its
  sides swapped (`RMINUS` over the inputs a spec's `MINUS` names in the other order) states the
  spec's join, so the guard no longer refuses it.

* **A write that departs from the plan names every departure at once.** A build or a batch
  measures the record classes, the organism scopes, the joins and the stated values of the
  tree it would leave and raises one `PlanDeparturesError` carrying `Problems`; the tool
  raises them as one `ProblemsRefusal` ("Nothing was written."). Each departure is a
  `Problem` keyed by its own `Check` member (`the_tree_to_its_record_classes`,
  `the_intersect_to_its_organisms`, `the_join_to_the_spec`, `the_value_to_the_spec`,
  `the_slot_to_its_step`, `the_subtree_to_the_spec`, `the_tree_to_its_read_back`) and placed
  with `under()` on its criterion and search. A build that sends four values the spec states
  otherwise is refused once with four problems, and nothing is posted.

* **A commit plans against what WDK holds.** Every commit reads what WDK holds for each
  mapped step before it plans (`reconcile_sync_state_with_wdk`, called by `commit_tree`,
  so the edit, the build, the recovery resync and the snapshot all read first; a read that
  fails writes nothing), and the planner compares the plan with it, so a refused
  search-config PUT or recreate POST is written again by the next commit. Nothing held is
  kept between commits, and the planner never falls back to the tree before the edit. A
  gold strategy's id-list datasets are made by the commit path after the record-class
  check, so a refused gold tree leaves nothing on WDK. A filter WDK still holds after a PUT that left it out
  is WDK's own default and is recorded, not refused. A live-tree check keeps the mapping of
  a step WDK still holds, so a step a stopped commit made is not made twice.
  `last_pushed_ast` is gone.
* **A saved or internal strategy is kept whole or not at all.** `commit_tree` refuses a
  tree the site cannot run before any write, for every role. A saved subtree or a gold
  strategy that stops, fails its strategy check or departs after the put is deleted with
  every step it made; a saved subtree is put unsaved and marked saved once it reads back.
  A saved subtree reads each copied value as the source holds it. A build and a recovery
  resync read their outcome through one mapping (`outcome_of`), which keeps every draft
  and names the strategy only when the tree was put; a rebuild that left the tree in place
  still names it and its zero steps and refreshes the gene set. A gold thread is named
  without the internal tag.

* **A saved subtree, a gold strategy and a seed measurement go through the one commit
  path.** Each commits its tree with no prior tree and a fresh sync state: a saved subtree
  as a saved strategy, a gold strategy and a seed as internal ones. Every value is stated,
  so each is validated once, and each step carries its weight, filters, expansion and a
  colocation's own parameters; a refused or open step refuses the whole write and names
  every step it refused, and the steps already made are deleted.
  `services/experiment/materialization.py` is gone, and no module but the commit path's
  own creates or patches a step.

* **A build goes through the one commit path.** `build_strategy_from_spec` replaces the
  graph and commits it with the tree it held before as `old`, so a rebuild writes only the
  steps that moved: a moved value is a search-config PUT on the step WDK holds, a moved
  search a new step and new combines above it, and the WDK steps a recreate replaced or the
  rebuild dropped are deleted after the put. A draft or a refused step is a failed step of
  the build, a step above it is skipped, and no strategy is put. The WDK ids a recreate
  replaced are kept on the strategy row (`replaced_wdk_step_ids`) until a put deletes them.

* **The organism fold drops by count only.** a2 bound `c_epitope` (GenesWithEpitopes, 882
  genes) linked to the organism requirement alone, and `set_structure` dropped it because it
  "links only the organism Plasmodium falciparum 3D7, which c_phylogeny already runs on", so
  the final strategy no longer required the mapped epitopes the consult had promised.
  `spec_fold._OrganismReading.redundancy` now finds a leaf redundant only when its count
  equals the gene count of the organisms it binds (`universe_counts`); the link-only branch,
  `OrganismDrop.met` and its sentence are gone, and `fold_organism_universe` no longer reads
  the requirements. `StructureDrop.met` is true for a duplicate input only.

* **A named alternative makes a choice.** e10 asked whether "an InterPro or Pfam search" finds
  more genes than a gene name search; the binding took Pfam alone and the facts showed it as
  the site's default with no word of the choice. `value_source` now returns
  `chosen` when a request message joins the value to another entry of the parameter's
  vocabulary the binding leaves out (by "or", "and", "versus", a comma or a slash), and the
  label, taxon and dataset restatements go through `stated_source` in the same module. A
  stated source is a `StatedSource` (`domain/strategy/stated_source.py`) only
  `value_source.py` constructs, and `BoundValue.sourced` refuses the bare "stated". The
  parameter's display name and vocabulary reach `value_source` as one `ParamSheet`.

* **Entries that share a name are one name.** A lookup listed IPR050205 and IPR050236, both
  "SERINE/THREONINE-PROTEIN KINASE", and one run bound IPR050205 alone (9 genes) while
  another run of the same request bound all nine phrase entries (23 genes), with no word of
  the choice. veupathdb-py 0.9.0b16 groups the entries whose
  names past their accessions fold equal (`same_named_groups`): the exact step names none of
  them for that name, and `VocabLookup.same_named` lists the groups a lookup kept.
  `LookupRecord.same_named` (`ai/agents/lookup_record.py`) holds them by name, and
  `_frame_lookups.pick_problems` refuses a multi-pick binding that holds part of a group
  (`Check.SAME_NAMED_SUBSET`): "IPR050205 and IPR050236 share the name
  'SERINE/THREONINE-PROTEIN KINASE'. Bind both, or ask which one on the card." An entry a
  request message names by its accession binds alone.

* **One transform reader, by the input class.** `list_transforms` took a free `record_type` and
  listed the searches listed under it, so a transcript plan read with `record_type="gene"` saw
  only `GenesFromTranscripts` and FRAME reported that the site has no orthology transform. It
  now takes no argument: `services/strategies/record_classes.py::transforms_accepting` lists, across
  every record type of the site, the transforms whose primary input accepts a record class of a
  bound criterion (every transform when none is bound), each with the record type it is listed
  under, so a protein plan on OrthoMCL still reads `GroupsFromSequences` under `group`.
  `role_problems` names the same list. A FRAME `site_has_no_search` report stands only when a
  catalog read of the pass covers the plan's record classes (`frame_result_checks._covers`); otherwise
  FRAME is sent back once, and a report it keeps reaches the Lead as an `absence_not_read` gap
  that names the read that answers it.

* **One rename tool and one definition of obsolete.** The building pass held a second
  `rename_strategy` (`ai/tools/standalone/conversation.py`) that took a required description,
  wrote it as the strategy's stated description (sent to WDK at the next push in place of the
  sentence read off the root), renamed a strategy with no step and renamed only the graph when
  the turn named no thread. It is deleted: the Lead's `strategy_rename.rename_strategy` is the
  one rename, its WDK write stays `naming.put_the_name_on_wdk`, and
  `test_one_rename_serves_every_agent.py` holds one definition. A term is obsolete when the
  first word of the term name in its site label is "obsolete"
  (`obsolete_terms.says_obsolete`); the lookup check of `_frame_lookups` and the count path
  read it, and `test_obsolete_has_one_definition.py` holds the word to that module. The count
  path once took the word anywhere in the label; on the 5,991 recorded GO entries both rules
  agree.
* **A tool argument's shape is in its schema.** The checks a tool body made on the shape of its own
  arguments moved onto the argument types, so the model reads the rule in the tool schema and
  pydantic-ai refuses another shape before the body runs: a download's `output_format` is
  `csv`/`tab`/`json` and a gene set export's `csv`/`txt` (`Literal`), a WDK step id is above 0
  (`WdkStepId`), a control set id and a conversation id are UUIDs whose description says a WDK id
  is another id (`ControlSetId`, `ConversationId`), a comparison takes at least two variants
  (`ComparedVariants`), a gene set name is not blank and a pasted list holds a gene and names no
  step (`GeneSetName`, `PastedGeneIds`), a count filter is one `only` object with a column and its
  values (`TallyOnly`), and the two groups of `run_eda_compute` share no label (`GroupBLabels`,
  which replaces the `refuse_shared_labels` argument validator). The refusal guidance reads an id
  argument held as a UUID.

* **A shape error is charged to the refusal ledger, never to the tool's retries.** Before, an
  argument the schema refused was a pydantic-ai validation retry: it charged no key, and a fourth
  shape error in a row on one tool ended the run (`Tool 'download' exceeded max retries count of
  3`). Now `ChargedArgumentRefusals` (`platform/refusals.py`) answers every argument validation
  failure of a tool `KeyedRefusalToolset` holds (the toolset marks each tool definition's
  `metadata`; a tool outside it keeps pydantic-ai's retries, as its body refusals do) in
  `on_tool_validate_error`: a schema error is one problem per invalid field, keyed by
  check `arguments`, the arguments that parsed and `<tool>.<field>` (`refusal_keys.py::
  argument_problems`), and a validator's `ModelRetry` is keyed as a body refusal is. Both are
  charged through the one rule a body refusal takes (`answered`) and raised as `CallRefused` or
  `CallSpent`, a `ToolFailed`, which pydantic-ai answers without spending a retry. The capability
  marks the refused result corrected in the event stream, since a validation failure runs no
  execute hook. A call of the tool that runs clears its shape keys, as pydantic-ai resets a
  tool's count. `agent_capabilities(carried, toolsets=...)` gives an agent the capability whenever
  its toolsets hold a `KeyedRefusalToolset` at any depth, so no builder pairs the two by hand, and a
  test reads every production `Agent(` and refuses one whose capabilities are not built from its
  own toolsets. The event stream wrapper makes a run stream its nodes; every keyed agent already
  runs through `run_stream_events`.
* **A message names only its agent's tools, and a test holds it.** Layer 1 reads each agent's
  static texts, layer 2 scans every literal an agent can reach across Strategist and the three
  libraries, and layer 3 fails a test whose model request names a tool it does not offer
  (`decisions/a-message-names-only-its-agents-tools.md`). The rows it found are neutral now: the
  build and edit refusals say to frame the request again, a column read says to read a sample of
  the records, a combine variant is tested by a control test, the verification card rule names no
  tool, the escape hatch and the step-id descriptions name no sub-agent tool, and FRAME's
  phyletic readings name no builder, which a site without the OrthoMCL taxonomy does not offer.
  An approval card is kept in the conversation so far in words ("approve adopt separating
  strategy"), since the sub-agents read the same exchanges and hold none of the Lead's cards.
  FRAME's `set_criterion` description names no phyletic builder, and the Lead, Explore and VERIFY
  are told about `read_gene_record` in a pin that only a site with gene records renders. Layer 2
  now follows pinned sections, model fields, durable bodies and the graph nodes that write state. Strategist takes
  veupathdb-py 0.9.0b15 (a phyletic refusal names no host tool) and veupathdb-mcp 0.9.0b20 (no
  catalog text or EDA guidance names a tool). `test_tool_surface_agreement.py` drops its token
  list.

* **Every agent is told only its own tools.** Explore gains `read_experiment` (another site's
  experiment its own search showed this turn) and `get_record_types`, its catalog reads carry
  descriptions of their own, and it is pinned the open EDA filter sheet; it holds no
  `ask_eda_cut` and states the cut it chose. A text two agents share states the fact or the
  action and names no tool: the EDA descriptions and the compute result say the export into a
  strategy step is Build's, the sweep refusal and descriptions name no control set tool, a STALE
  ledger line says to read the live strategy (the Lead's instructions name
  `get_live_strategy_state`), and the edit and contradiction refusals name the framing pass.
  The WDK 404 and 422 directives name no tool by default (`NEUTRAL_NEXT_ACTIONS`); FRAME passes
  its own (`FRAME_NEXT_ACTIONS`) and carries the catalog retry lines that left `safety.md`.
* **Strategist takes assistant-core 0.9.0b5.** The api started on a fresh database could exit:
  the checkpointer's setup ran under the 30-second turn deadline while LangGraph's concurrent
  index builds waited on the warm-up's index sync, and the cancelled build left an invalid index.
  The runtime now runs the setup unbounded and rebuilds an invalid checkpoint index on entry. Its
  scripted helpers read a refusal by either error outcome (`refused_returns`, `tool_return_parts`),
  so the scripted model's own copies of the two readers are gone.

* **The scripted model reads a refusal in both shapes.** Since a refusal is counted per key,
  every refusal a tool body raises reaches the model as a `failed` result (`CallRefused`), and
  only a schema refusal stays `retried`. The scripted model read refusals as `retried` alone, so
  it took a refused call for an answer, or never saw the refusal and sent the call again: seven
  e2e flows failed (FND-12 drew 20 corrected "Choose a search" rows where one is right, the
  five-node journey built 0 nodes). Every arc now reads through the runtime's `refused_returns`
  (either error outcome) and `tool_return_parts` (neither); the unit
  harness sends a tool refusal as `failed`, as production does. C7 and the conversation-count
  test read only what they made, and C6, which reads the whole account, holds it alone, because
  every e2e worker acts as one user.
* **A share hides the owner's uploaded studies.** With "Include what it read from your account"
  off, a shared thread and a copy no longer show a study the owner uploaded: the EDA calls that
  name it lose their contents, its analysis-state part is left out, a reply block that names it
  (its id, or its study or analysis name, even split across deltas) reads as not shared, and any
  other chunk that names it has the mark replaced. One predicate, `domain/account_datasets.py`,
  says which dataset is an upload.
* **The chat debugger's mock run is a host run.** `--mock` needs `strategist_scripted`, which the dev api
  image lacks, so `devtools/README.md` documents it on the host through the editable install. The
  gene-list parser, which only the scripted model reads, moved to `strategist_scripted/gene_list.py`
  beside the writer's shared prefix. The image test now refuses any production-stage COPY whose source
  holds `src/strategist_scripted`. One autouse fixture (`tests/_support/scripted_flow.py`) answers no
  decisions and serves the text search as universal wherever a conftest opts in.

* **Production cannot mint a dev login.** `create_dev_login_token` and `set_dev_login_cookie` are
  `strategist_scripted/dev_login.py`; the minter signs the same `SessionToken` through
  `platform/security.py::encode_session_token`, which `create_user_token` also signs with. A test
  refuses any production module that names a minter, the cookie setter or a `dev_login=True` claim.

* **The dev routes ship only to tests.** `routers/dev.py`, `services/audit/sample_run.py` and its
  JSON are `strategist_scripted/dev_routes.py` and `strategist_scripted/audit/sample_run.*`;
  `create_app` mounts `scripted().dev_router` only in a mock deployment. The OpenAPI generator refuses
  any path under `DEV_ROUTE_PREFIX` (`routers/dev_site_login.py`) instead of reading the routers.

* **The seeds move with the scripted model.** `data/seeds/`, the seed catalog and types
  (`services/experiment/seed/`), the organism marks and the recorder (`devtools/seeds.py`, now
  `python -m strategist_scripted.seeds`) are `strategist_scripted/seeds/`; no runtime path read them.
  `materialize_step_tree`, which only the recorder called, went with it.

* **The mock leaves the strategist package.** `ai/models/mock/` is `strategist_scripted/models/` and
  `ai/audit/mock*.py` is `strategist_scripted/audit/`; the tests of the script moved to
  `tests/unit/scripted/models/`. import-linter forbids production code from importing the package,
  and a test holds `platform/config.py` as the one file that names it. The seeds' organism marks
  moved to `data/organism_params.json`. The literal-reach scan of the tool-name guard skips no
  mock directory, since `strategist_scripted` is outside the packages it scans. See
  [the mock model ships only to tests](decisions/the-mock-model-ships-only-to-tests.md).

* **Production reaches the scripted model through one seam.** `strategist/ai/scripted.py::scripted()`
  imports `strategist_scripted` by name and returns its `SCRIPTED`, one `ScriptedDeployment` record of
  the stand-ins a mock deployment runs instead of a provider: the model, the intent, route and operator
  readers, the no-decision transport, the injection judge and the three audit models. `Settings` refuses
  `STRATEGIST_CHAT_PROVIDER=mock` when the package is not importable, so a mock deployment of the
  production image fails at boot. The judge and the no-decision transport live in the package now.

* **The e2e image stage adds the scripted model.** `apps/api/Dockerfile` names its stages: `runtime`
  (the production image), `e2e` (`runtime` plus `src/strategist_scripted`), and a last `FROM runtime`,
  so a build with no target ships no scripted model. `docker-compose.e2e.yml` and CI's e2e build name
  `target: e2e`; a unit test reads the three files.

* **A share link can carry the strategy and its context.** A new link carries it unless the owner
  clears "Include the strategy and its context" (`conversation_shares.include_context`; a link
  made before the box keeps it out). `GET /api/v1/shared/{token}/context` serves the strategy and
  the bound study redacted once on the server (`services/conversations/shared_context.py`), with
  the input rule in `domain/private_inputs.py` and the upload predicate in
  `domain/account_datasets.py`. See
  [decisions/a-conversation-is-shared-by-a-link.md](decisions/a-conversation-is-shared-by-a-link.md).

* **A refusal's check name comes from one closed set.** Every check a refusal names is a member of
  `domain/refusal.py::Check`, so a misspelled name fails the type check instead of opening a new
  budget; a test refuses a production key that names its check in free text. A key a call builds
  holds only what the call cannot know: the criterion and the search come from one `under()` where
  the call places its problems (the binding reads and the resolver, the unserved search, the EDA
  wait, the obsolete picks, a variant's required and phyletic problems). The bound-analysis check
  returns its problem instead of raising it. No key changes.

* **Strategist takes veupathdb-py 0.9.0b14 and veupathdb-mcp 0.9.0b19.** Both carry the refusal
  work: a read and a walk name every miss once, and a refused walk names the quantity it held
  back. The pins in `apps/api/pyproject.toml` and the two MCP build contexts in
  `docker-compose.yml` name the new tags.

* **Every stop names its tool and its refusal, and every spend is charged.** A Lead or Explore
  run whose tool spent its retries ends on "I stopped this turn when <tool> refused every attempt:
  ...", from the refusals the run noted per tool (`LeadRunCapture.refusals`), never the generic
  error; an answer that spent its retries quotes the last check of the answer. A sub-agent stop
  names the tool the library says ran out (`exhausted_its_retries` reads the message), not the
  last refusal of another tool, and its usage is recorded in a `finally`. A message reader that
  spent its output retries raises `MessageNotReadError`; the Lead and Explore end on "I could not
  read your message into its requirements: ..." and charge what the reader spent. The Lead and
  Explore charge a turn's spend outside the agent through one rule (`spend_charged_on_exit`): the
  Decisions sink is set for the reader and the run, and the charge runs on every exit, a stopped
  turn included. A failed request reading cancels and awaits its Decisions sibling. A cancelled
  model reading is awaited so its spend lands. A spent refusal key answers as a final failed call
  (`CallSpent`), never as a success.

* **Readers answer in strict output, and the compactor names every identifier.** The message
  reader's two agents (`_ModelReading`, `StatedRequest`), the note compactor (`CompactionResult`)
  and the audit synthesis (`SynthesisDraft`) ask for `NativeOutput(..., strict=True)`, so a
  provider with strict structured output constrains the answer to the schema; Anthropic's refusal
  of a grammar too large still falls back to prompted JSON (`platform/model_keys.py::_prompted_after`).
  A reader failure is never replaced by an empty `StatedRequest`. The compactor's refusal names
  every identifier the rewrite dropped, not the first 20. The audit agents keep their per-tool
  budget. The synthesis mock answers in text, and the deterministic mock compacts the notes into
  strict JSON that keeps every identifier, so the mock path runs a compaction that succeeds.

* **An answer check charges a ledger per key.** FRAME's twelve checks run as one output validator
  (`ai/agents/frame_answer.py::hold_the_frame_answer`); each returns every problem it finds as a
  `HeldAnswer` (`ai/agents/held_answer.py`), keyed by the check and the requirement, criterion or
  parameter it names, and every problem of one answer is refused in one `ModelRetry`. Each key is
  refused at most twice (`ANSWER_REFUSALS_PER_KEY`) on `AgentToolState.answer_ledger`, then let
  through, and every gap is read from the final answer, so a dropped question carries none. The
  last answer is refused nothing. A FRAME pass names each key its own tool calls spent and never
  corrected as one `refusal_spent` gap; a success clears the spent call with its ledger row. One
  cause is one problem: an unheld expression handle is the option check's alone. The searches the
  site refused are kept for the turn, so a later pass checks a "site refused" report against them,
  and one naming no known refusal is refused. A reading's unknown requirement key let through is a
  `reading_keys_unknown` gap. The Lead's rules and VERIFY's digest charge `TurnMarkers.answer_ledger`
  once per turn per key. `refusal_bound.py`, `REFUSALS_PER_CHECK`, `may_refuse` and the
  `output_refusals`, `refused_rules` and `refused_digests` counters are gone; a stored record that
  holds them loads with an empty ledger. A FRAME pass that stopped with no criteria bound quotes
  what it was told.

* **Explore checks every proposal and every variant at once.** `propose_readings` takes loose
  drafts (`ProposedReadingDraft`) and checks every one before it counts any
  (`checked_proposals`): each draft's shape, every search of every draft, a title used twice and
  a plan stated twice, in one refusal. A strict `ProposedReading` keeps its shape on the type and
  is built only through `drafted`, which returns the strict proposal or every shape problem. The
  plan's label is the spec's, read from the catalog definitions (`reading_spec`) before any id is
  read, so a repeated plan is refused with the other problems and before any count. A plan with its
  ranking weights inside `parameters` is named for its structure and for each search at once.
  `resolved_variants` reads every variant and names each one's stated values, phyletic lists and
  required parameters with no value (a required parameter with no stated, site-set or published
  value under the variant's stated parents, which WDK answers "Cannot be empty") in one refusal;
  each problem is keyed and prefixed by the variant's label once. A comparison counted in place
  adds "A step of the strategy is never a parameter" once to a refusal that names an unknown
  parameter. A transient error is still never a refusal. A `ProblemsRefusal` closes with one
  sentence chosen when it is built ("Nothing was recorded.", "written" or "read"), and
  `closing_of` is its one reader, so a refusal gathered into another closes once.

* **A criterion call names every independent problem once.** `set_criterion` runs its checks in
  stages (`ai/tools/standalone/_frame_stages.py`), and each stage names every problem it finds in
  one `ProblemsRefusal` keyed by check, criterion, search and parameter, closed by one sentence,
  "Nothing was recorded." (`refuse_problems`). The sheet stage holds the requirement numbers the
  list lacks, the answers the sheet lacks, a reading no question offered, a new binding's missing
  catalog read, missing why and unretrieved sources, a waiting criterion, the role, every unknown
  name (each with its own nearest names) and the undecided required parameters; the gene-set,
  saved-strategy and computed paths name their requirement, answer, waiting and role problems in
  one refusal; the read names every parameter the
  library refuses, one row each, with the portal route on the row another site holds; the value
  stage holds the radio pair, the upload, the organism and phrase words of every parameter and
  the lookup and obsolete picks of every parameter; the resolver names every row of the walk's
  one refusal, the quantities it held back among them, read through `FaultRow` and never by
  error class; every dependent the vocabulary under the bound parents refuses is named in one
  refusal, and the redecide marks clear only when none is; the binding stage names a kept reason
  the values outran, every pick its vocabulary gives no label and a reading whose values the call
  leaves out; and a count of nothing names every obsolete pick. A transform that carries the genes
  to an organism the bind leaves out is named for that organism alone. An expression handle no
  expression stands for joins the sheet stage, and one rule decides when a call states a new
  why (a criterion not held on the search, or one the controls chose), checked there with its
  sources; a call that keeps the held reason is never refused for the why it sends. A waiting
  criterion refuses alone, with only the requirement numbers; the requirement numbers also join
  a missing or unserved search. An unresolved saved-strategy reference is recorded as an open
  slot and answered as one (`next_step`), never refused. The refusals that stand alone (a bound
  analysis, an unserved or missing search, an unresolved gene set, a computed comparison, a
  strategy library with no user, drop_criterion's and a search name the enum guard does not
  know) are one keyed problem through the same builder. A later stage runs only
  once the stages before it pass, and nothing is refused after the criterion is recorded. WDK's verdict on the
  binding names each of its rows. The edit path keeps its validation payload until the strategy
  tools move to problems.

* **A recorded criterion is never refused.** `set_criterion` on an EDA-backed search records the
  criterion as waiting on its dataset and returns `SetCriterionResult(waits_for_analysis_on=...)`,
  with the instruction in `next_step`, which the model reads, and as its summary; it used to record the criterion and then raise the
  instruction as a refusal, which spent a retry on every waiting criterion (two of three in the
  recorded five-criterion pass). A missing dataset, an id bound to another search, and an id
  waiting on another dataset and an answer naming a parameter the sheet lacks are gathered
  into one `ProblemsRefusal` (keyed `eda_wait`, a lacked parameter keyed `answers` at its parameter), and
  nothing is recorded then. Both `set_criterion` paths, the sheet and the binding, branch on the
  wait before any parameter check.

* **A refusal is counted per key, and a transient failure is not a refusal.** `KeyedRefusalToolset`
  (`platform/refusals.py`) is the outermost refusal layer of the FRAME, execution, VERIFY, EDA,
  Explore, sweep and Lead toolsets. Every refusal a tool body raises (`ProblemsRefusal`, a plain
  `ModelRetry`, or an `AppError` the model can correct) is charged per key
  (`TOOL_REFUSALS_PER_KEY` = 3) and answered with `CallRefused`, so it spends none of the tool's
  retries. A call's key is its tool and the targets its argument model names (`call_key`): every
  argument, top level or one model deep, named `*_id`, `*search_name`, `label`, `column` or
  `record_type`, read from the tool's own schema, so `count_by_column` is keyed by its search and
  column and `read_gene_record` by its gene; a null or absent target is no target. A call that
  succeeds clears the keys it charged, as pydantic-ai resets a tool's count, and
  `TOOL_REFUSALS_PER_TURN` (20) refused calls end every later refusal of the turn. A call whose
  keys are all spent returns `SpentRefusal`, whose note names each key and its last refusal; a
  call with spent and live keys names the live problems and adds one line per spent key. The
  ledger, the spent answers and the count ride `TurnMarkers.refusal_book`, so a parked turn
  resumes with them. A refused call sent again is held without charge, and the next resend
  charges the problems it was refused with. A transient error, raised by a tool or let through
  the count of `set_criterion` and the stated-value reads, is a `TransientRetry`, never charged;
  a server error on the count is still recorded in `refused_searches`. The breaker counts a
  tool's transient failures (`ServiceOutageMemory.record_tool_failure`) and answers the fourth
  with the outage directive, the same failure as before. The count tools' raised retry ceiling
  (six, one per refusal) is gone with the per-tool budget it fed.
* **A commit checks the staged files; a push runs the whole-project gates in parallel.**
  `.pre-commit-config.yaml` sets `default_stages: [pre-commit]`, so a push no longer
  repeats the commit hooks; every whole-project hook is `stages: [manual]`, and
  `scripts/pre-push.mjs` runs them at push, `shared-ts-openapi` first and the rest together.
  `next build` and `pip-audit` left the hooks: CI's new `build-web` job builds with a
  `.next/cache` cache, and the API integration tier runs on every push. See
  [verification gates](conventions/verification-gates.md).
* **The test tiers load less and split by file.** Each CI API group runs whole test files
  (`strategist.devtools.split_tests`), so a worker imports only its group, and the groups check
  reads no test; pytest loads no langsmith or logfire plugin; vitest loads Testing Library,
  jest-dom and the query client only in a jsdom file and msw only in a file that imports its
  server. The mypy cache is keyed by commit alone, CodeQL runs one job per language with no
  build and keeps only its newest database of each kind, and a change to `.github/` or
  `packages/spec/` runs the jobs it can break.
* **CI runs recorded tests only.** No CI job reaches a live site or a model, and nothing
  runs on a schedule: `ci.yml` lost its nightly trigger, and a hand-started run refreshes
  the recorded API test durations. `wdk-nightly.yml` and `mcp-nightly.yml` are deleted;
  the `live_wdk` lane, the MCP admission run and the recording refresh run by hand.
  `check-test-sites.mjs` refuses a workflow that runs a live lane, and the e2e tier stays
  behind `E2E_ENABLED` until it replays recordings. The backlog item "QA sites need a pass
  for automated clients" left: nothing automated reaches QA from outside the network now,
  and what remained of it is "The e2e tier runs on replayed recordings". See
  [CI runs recorded tests only](decisions/ci-runs-recorded-tests-only.md).
* **A model reading a settled decision cuts short is still metered.** `read_message`
  waits for the cancelled model reading to end, so the spend of a run that reached the
  model is recorded before the turn absorbs the meter.
* **Parallel browser test workers no longer delete each other's rows.** Every worker acts
  as the account's one Strategist user, so global setup clears the account once, each test
  deletes only the conversations and gene sets its own requests created, and a test tagged
  `@whole-account` runs while no other test holds the account. The e2e stack allows a turn
  per worker, and the suite runs at 1680 px, where the rail docks. The backlog item
  "Parallel browser test workers act as one user" left.

## 2026-11-22

* **A strategy reaches WDK through one commit path.** `services/strategies/commit_tree.py`
  plans each step against the tree before it, validates every step it writes once (a value
  that moved is stated, the rest is context) and returns every refusal together: a refused
  step WDK does not hold is a draft, one it holds is a failure, and either keeps the tree
  from being put. A new step is created without its filters, the filters WDK added are kept
  beside the sync state, and the step's own filters follow in one search-config PUT that
  carries the held list with the plan's change; a filter change on a leaf is a search-config
  patch, on a combine a recreate. The tree is put, a ranking is sorted by weight when a
  weight moved or the root did, the steps a recreate replaced and the steps the graph
  dropped are deleted after the put, and the strategy is read back: every setting WDK holds
  other than the parameters is compared with the plan, and a difference is a failure that
  names the field. The edit path, the snapshot materialize and the resync after recovery
  run through it; the filter pass and the sort in `sync.py` and `step_wdk_push.py` are
  gone, and an import-linter contract names the modules that may import the step writers.
  Each step carries the filters WDK added (`filters_wdk_added`, recorded from the read
  after its create and persisted with the graph); a held step whose last push failed
  with no record is finished by the next commit before anything else, the WDK ids a
  recreate replaced wait in the sync state until a put lands, a step WDK does not hold
  states every value it carries, and a unit test names every module that calls a WDK
  strategy write.

* **Every value shown to an agent reads back.** A filter with no clauses is shown `[]`
  and `[]` binds `{"filters":[]}`, the text WDK's no-filter value is; a value stated back
  as shown is the held value, by one rule in the reader that knows the held values, for
  FRAME, variants, edits and typed operations; the strategy graph BUILD and VERIFY read
  shows every value whole, and the turn briefing says when it cuts one. The left step of an
  at-least-one genome reading is shown and held for a rebind as the census its reading came
  from, under a line that states the reading in full, so a rebind on its organism keeps the
  reading. `build_phyletic_expression` is offered only where the site's declared record
  types list OrthoMCL's `helper` record, the one rule veupathdb-mcp reads
  (`serves_ortho_taxonomy`); a site whose record types cannot be read is offered no
  builder, and the next call reads them again. A value given back stands only while its
  parents keep their read value, and a held child, given back or left out, under a parent
  whose read value moved is read again and refused in one wording (`MovedParentError`:
  the parent old to new, what the child held, at most five ranked entries, state it again).
  An options read never refuses for a held sibling: it notes it in the result's `note` in
  the same words and binds nothing. A parent moves only when its read value is not the same
  value as WDK reads it (a multi-pick is its set of terms), and every binding path (FRAME
  rebind, variant, edit, typed operation, options read, card pick, build, control test)
  reads through the one reader with the held values, so a held child left out of a FRAME
  rebind or a card pick is read again too. Every comparison of two parameter values, the
  site's outside changes included, is `==` on the value types (veupathdb-py `KindValue`),
  or `same_param_value(name, kind, ...)` for two held values or the phyletic expression.
  The reader returns `BoundValues`, whose sentinel ruff's banned-api rule guards; the
  param-equality gate reads wire text only; the binding test derives its binders and
  entries, maps tool functions to eight paths of five cases, and names the already-bound
  writers. See
  [a value is read by its parameter](decisions/a-value-is-read-by-its-parameter.md) and
  a required genome list is asked from its counts.
* **One resolver names a vocabulary entry, and a search's organism parameter is read
  from its declaration.** With veupathdb-py 0.9.0b12 and veupathdb-mcp 0.9.0b17, a text
  binds an entry only by the exact step; every other text is refused with the five
  entries `rank_entries` holds nearest, led by the entry one Decisions choice picks, which
  never binds (at most five choices per refusal, none from a served tool). The organism
  parameter is the one marked `highlightReferenceOrganisms`, or else the one with
  `organismProperties` whose every leaf is an entry of the site's organism list
  (`veupathdb_mcp.catalog.organism_parameter_of`), so FRAME's organism refusals hold on
  `GenesWithAlphafold` and a mass-spec assay is never read as an organism. Every sheet
  Strategist formats names its organism parameter that way, and `list_organisms` is read
  from `veupathdb_mcp.catalog`. See
  [one resolver names a vocabulary entry](decisions/one-resolver-names-a-vocabulary-entry.md)
  and [type correspondence](wdk/strategist/type-correspondence.md).
* **A shown value is stated back unchanged, and a vocabulary text binds only by an exact
  entry.** Every value a work order, tool result or pinned line shows an agent is the
  stated form of its kind, a value no form reads back to is marked as kept, and a re-bind
  on the same search keeps the values it leaves out. A text that names no entry exactly is
  refused with ranked candidates on FRAME, edits, variants, `count_search` and readings
  alike; the FRAME vocabulary pick and its card are gone, with the decision that recorded
  them. See [WDK-MAP-002](wdk/strategist/rules/strategist-mapping.md).
* **An organism, an audit genome and a plan's organism name an entry only exactly.** The
  organism gate binds the entry a message states whole or one the words name exactly
  (folded), and asks every other requirement on the card over five ranked entries that a
  Decisions choice may lead; no choice binds an organism, and the floor it read is gone. A
  picked plan names an open organism only by an exact entry, and an audit genome name
  resolves the same way, else is unresolved with ranked suggestions. The ordered ortholog
  organisms of a gene record read are led by a Decisions choice under the turn's words.
  A Decisions call is bounded by `DECISIONS_TIMEOUT_SECONDS`; the combine-operator floor
  is `DECISIONS_OPERATOR_MIN_CONFIDENCE`. The ledger's frame and constraint sections, a
  card answer, a control test result and `get_strategy` (under `parameters`) show stated
  values, and a sweep level is read by its parameter's declaration. See
  an organism requirement holds a site entry.
* **An empty value is read as its parameter allows it.** With veupathdb-py 0.9.0b9 and
  veupathdb-mcp 0.9.0b14, `""` (and `[]` for a multi-pick) reads as the parameter's empty
  value only where it publishes `allowEmptyValue: true`, and is refused elsewhere; an
  options read shows a facet's `range` only when it read one, and its `query` says so. The
  FRAME instruction, `lookup_phyletic_codes` and the phyletic help call `included_species`
  and `excluded_species` one string of codes separated by commas. A comparison variant's
  empty pick is no longer replaced by the site default. Every kind has an empty value, so
  an empty number or date is `null` in the web and an empty number field no longer
  reads as 0; a multi-pick reads its selected counts. A filter's empty value goes out as
  `""` and stays apart from `{"filters": []}`; the canonicalizer refuses an empty value its
  parameter does not accept; the editor refuses text that is no number by the parameter's
  name. A value WDK holds that no kind reads is a `HeldValue` in the step's one
  parameter map: it survives every edit, copy, rebuild, variant and site read, goes back
  to WDK unchanged on every push, and is replaced only when someone states it; a value is canonical once, when
  it is stated, and every push sends the map as it is; WDK's
  step validation is carried on import and kept across a session load. See
  [the value decision](decisions/a-value-is-read-by-its-parameter.md).

## 2026-11-21

* **A value is read by its parameter, and a filter clause is bound by its facet.** With
  veupathdb-py 0.9.0b8 and veupathdb-mcp 0.9.0b13, the parameter declaration gives the schema
  a model states a value in, reads the statement under the bound parents, writes the wire
  string and gives the one refusal. Every tool takes native values, the tree tools included,
  and the typed wrapper stays for HTTP, storage and the web. A filter statement names a facet
  by its exact term or display, the facet decides `type` and `isRange`, and the shorthand is
  removed everywhere. A bound range is read from the term summary under the other clauses,
  and a range that selects nothing or a count below `minSelectedCount` is refused. The step
  editor saves a dataset through `POST /api/v1/sites/{siteId}/datasets` and commits its id.
  See [the value decision](decisions/a-value-is-read-by-its-parameter.md) and
  [the filter decision](decisions/a-filter-clause-is-bound-by-its-facet.md).
* **A parameter the site sets is never asked for.** A hidden or read-only parameter is
  site-set on its type (veupathdb-py `site_set`, `bindable`), so no sheet, question or card
  holds one, and a proposal of one is left out with a named correction. The model sees stated
  parents, and code that mirrors WDK reads wire parents. `SiteSetParameterError` replaces
  `HiddenParameterError`, and Strategist's `site_fixed` class is now `site_set`. See
  [the decision](decisions/a-parameter-the-site-sets-is-never-asked-for.md).
* **A carried site-set value is never asked for.** A FRAME pass reads the site-set names of
  every search its draft carries before it runs, and its question check holds a parameter by
  that state, not by what the researcher is shown. A search the catalog cannot read is left
  out of that read. An edit counts a site-set value a re-bind adds as no change; each turn reads the names
  when it opens and keeps none. The catalog's
  refusal of a site-set value names the search itself.
* **The UAT uploads say strategist.** The test account's gene list, DESeq counts and
  phenotype uploads on PlasmoDB and VectorBase, and the three live-check datasets on
  PlasmoDB, were uploaded again under `strategist` names, and the old uploads were deleted.
  [UAT sites and accounts](uat/sites-and-accounts.md) lists the new ids.
* **A ranked result is counted by score in one read.** The verdict reads the root step's
  `wdk_weight` histogram, one row per gene, so a result of any size shows its genes per score.
* **A weight changed on the site reaches the spec.** The strategy diff reports a step whose
  weight moved, the replay restates the criterion's weight, and the Lead's briefing names it.

Earlier log entries (2026-08-09 to 2026-11-14) are preserved in git history.
