---
type: Decision
title: A thread answers in Explore or Build
description: Each Strategist turn runs one of two agents in one graph, Explore or the single agent (Build), chosen by the thread's mode and, in Auto, by one Decisions call on gpt-6-luna with a 0.65 build floor; a resume goes back to the agent that parked, Explore proposes whole plans (searches and their combines, counted locally, named by Strategist) and offers each as a build row under its reply beside the question rows it writes, a plan may start from the thread's strategy by one operator, a clicked build row pins its plan to the single agent as the plan to build, and the mode is a row Strategist owns. A second assistant, a structured Luna router call and a mode column on conversations were rejected.
tags: [modes, explore, router, decisions, single-agent, graph, persistence]
generated: { by: claude-code/opus-5.5, at: 2026-11-06T00:00:00Z }
status: superseded
---

> Superseded by [one agent probes drafts through AnswerService before committing a strategy](one-agent-probes-before-it-builds.md).

# What was decided

**One graph, two agents.** Strategist's graph is
`route -> apply_row | explore | single -> finalize_turn` (`ai/graph/builder.py`). The route node (`ai/graph/route_node.py::route_turn_node`) picks the
agent, writes the route into the turn state's `mode`, and on a fresh turn emits a
`data-turn-route` part, which the web reads to mark a reply "Explore". On a resumed turn the
Explore node emits the part itself (`ai/graph/explore_node.py`), so every reply Explore wrote
carries the mark. `finalize_turn` runs after either agent. Explore runs no check, so it
writes no case memory.

**The thread's mode.** `ChatRequestBody.mode` is `ThreadMode` (`auto`, `explore`, `build`;
default `auto`, `domain/modes.py`). Any other value is refused with 422, the retired `strategy`
included. The dispatcher stores the mode a new message carries in `conversation_modes` (one row
per thread, keyed by conversation id, cascade on delete). It writes nothing on an approval
resume. `ConversationResponse.mode` reads the row back, and a thread with no row reads `auto`.
A branch or a copy opens on the source thread's mode, and a revert keeps it.

**Build.** A Build turn goes to the `single` node. A click on a follow-up row
(`ChatRequestBody.rowId`) goes to the `apply_row` node, which applies the stored row by id, and
then to `single`. A click on a question row (kind `ask`) goes to Explore in any mode
(`FollowUpRow.route`). In a Build thread a question row says "(switches to Auto)" beside its
words, and a click switches the thread to Auto before it sends the row, so the next typed
message is routed again; in Auto or Explore it shows no note and changes no mode. The web
decides both from the thread's mode and the row's kind in one place
(`content/parts/rowSwitch.ts`).

**Who answers a turn.** The route node decides in this order:

1. A resume goes to the agent that parked the call (`parked_route`): a completion turn that
   carries the parked durable call's answer, and an answer to the parked card. A typed message
   over a card Explore parked is a new message: it routes by the mode (the router in Auto), and
   the card closes. This holds for a preference to remember, the account ask and a sweep. A typed message over a card the single agent parked goes to the
   single agent, which reads it as its next message, and the card closes. In the web, typed words over a consult card whose question allows notes
   answer the card as a note. Over a card whose question takes no note the words are sent as a
   new message (`takesTypedNotes` in
   `features/conversation/content/parts/consultDraft.ts`).
2. Mode `explore` goes to Explore and mode `build` to the single agent.
3. In Auto, a turn with no words goes to the single agent, and the router decides every other
   turn.

A resume of a card or a task parked under any phase but `explore` goes to the single agent
(`domain/modes.py::route_of_parked_phase`), so the single agent parks under its own phase.

**The router.** `ai/graph/turn_route.py` asks the OpenAI Decisions API on `gpt-6-luna` one
choice question, `build` or `explore`. The request holds the measured instructions, the last
2,500 characters of `exchanges_text` over the thread's exchanges, the last 1,500 of
`strategy_line` (the step count, the final step's title and its count) and the last 4,000 of
the message. The turn goes to Build only when the build probability is at least
`BUILD_PROBABILITY_FLOOR`, 0.65. A refusal, an error, a key refusal or 5 seconds without an
answer routes to Explore. Explore offers each buildable reading as a build row under its reply. A mock
deployment routes by the `[[arc:<name>]]` token (`strategist_scripted/models/route.py`): an arc whose name
starts with `explore` goes to Explore.

**Who pays for the router.** The router always runs on the deployment's OpenAI key, also when
the researcher's own key pays for the turn (`decisions_on_the_deployment`,
`platform/model_keys.py::deployment_provider`). Its spend is charged to the turn's usage rows
as paid by the deployment. Before the call, the route node reads the researcher's monthly
deployment allowance (`services/turn_payment.py::spent_deployment_budget`). This has two
consequences:

- When the allowance is spent, every Auto turn goes to Explore with no router call.
- On a deployment with no OpenAI key, every Auto turn goes to Explore.

A researcher who wants Build then picks Build. A database error on that read fails the turn.

**Explore.** `ai/explore/explore_agent.py` runs on `LeadDeps`, so Explore shares the thread's
model history ([a thread carries its model history](a-thread-carries-its-model-history.md)),
the stated words, the memory store and the site with the single agent. None of its tools
writes the strategy. Its own toolset holds the catalog reads, gene records, the live strategy
state, the gene set listing, the memories, `propose_readings` (counts readings without a step)
and `consult_user`. The catalog reads are `search_for_searches`, `get_search_overview`,
`get_parameter_options`, `get_record_types` and `read_experiment`, each with a description
written for Explore (`ai/explore/explore_tools.py`). `read_experiment` reads only
another site's experiment that one of Explore's own searches showed this turn
(`LeadDeps.shown_experiments`). Every text Explore receives names only tools Explore holds, so
no text points it at a tool that writes the strategy. Explore is pinned the open EDA filter
sheet (`pinned_eda_sheet`) so it writes filters from the values it can see; it
holds no `ask_eda_cut`, and where no message states a cut it chooses one and says which in the
reply. From the EDA and sweep toolsets it takes only the names in an allowlist
(`_SHARED_TOOLS`): the EDA reads and analyses and the parameter sweep, so a tool added to
either toolset later does not reach Explore. The research tool source (literature and web
search, with no tool that writes) is admitted whole.
`test_explore_holds_no_tool_that_writes_the_strategy` pins the 28 static tool names; the
research source's tools are served at run time and are not in that set. An Explore turn runs
under the per-turn limits `lead_usage_limits()` (requests, tool calls and tokens), with the
stop replies and the model usage part a Build turn uses.

The route node asks one Decisions request of a new message, with two predicates from
`message_reading.md`, `off_topic` and `remember` (`ai/graph/off_topic.py::read_off_topic`,
metered to the turn on the key that pays). The turn's flag is `off_topic` and not `remember`, so
a request to keep something for later conversations is in scope; the reader sees each attached
file by its name and media type (`AttachedFile.description`), and a question about a file's
content is in scope unless its own words are not. The flag is kept on the message's turn markers;
the agent takes it as the turn's classification, and the single agent's rows check
(`ai/single/agent.py::end_on_rows`) reads the same flag, so an off-topic turn ends on its
redirect with no rows. A check the service does not answer flags
nothing, as a flag the reader's Decisions view does not answer is false. A
message read as `off_topic` keeps its tools
(`test_an_off_topic_turn_keeps_its_catalog_read_and_the_redirect`) and is pinned the instruction to answer in two
sentences with what Strategist does (`EXPLORE_OFF_TOPIC_REDIRECT`), as the single agent's is;
a reply longer than the redirect cap (`OFF_TOPIC_REPLY_MAX_CHARS`) is refused once through
`ai/lead/turn_contract.py::correct_once`. An empty tool list under instructions
that still name tools made the model write tool calls as text. The reader keeps the pathogens,
hosts and vectors the sites cover, their biology and the literature about them in scope, so a
literature question is not `off_topic` (`message_reading.md`). The research reads are named
only by an instruction pinned when this turn resolved the `research` source
(`ai/agents/research_reads.py`); a turn without it is pinned that literature and web search are
unavailable, so the reply says so instead of answering from memory. The single agent pins
its own the same way.
Explore writes markdown, and links a paper or a page only by the exact url a research read of
the turn returned; see
[the product renders the facts](the-product-renders-the-facts-the-reply-narrates.md).

**The explore role.** `explore` is a role in every tier and a stage on the Settings picker
("Exploring"). `EXPLORE_MODELS` (`platform/model_catalog.py`) maps each provider and tier to
its explore model: on OpenAI GPT-6 Luna for fast and default, GPT-6.1 Terra for balanced,
GPT-6.2 Sol for quality; on Anthropic Haiku 5.5 for fast and default, Sonnet 5.5 for balanced
and quality; on Google Gemini 3.5 Flash-Lite for fast and default, 3.8 Flash for balanced,
Gemini 4 Neon for quality. Every one of them is a model the deployment may pay for, and a
researcher's own key runs the same ones; GPT-6.2 Astra, Opus 5.5 and Fable 5.1 run Explore only
when a researcher picks one. The effort is the tier's thinker effort. The map is typed by
`KeyableProvider` and `TierName`, and every model is checked against the catalog at import.
There is no fallback for a provider or a tier the map lacks: a new one fails at import until it
gets its line.

A tier a researcher saved before the picker offered Explore holds no explore pick. When every
other pick matches one tier, the web takes that tier's explore model and effort
(`lib/models/tierFill.ts`): the Settings page shows the tier, and the next message stores and
sends the pick (`features/conversation/runtime/turnPicks.ts`). Picks that match no tier, and a
researcher with no picks, are left as they are.

When Explore's model never answers, its stop reply names the Exploring stage
(`fallback_prose(..., own_stage="explore")`); every Build stop reply is unchanged.

**The hand-over.** Explore proposes a plan only when one would answer or test the question;
many turns end on research, hypotheses, forecasts or experiments alone. A proposal
(`ProposedReading`, `services/experiment/reading_count.py`) is the catalog searches of one plan
and how they combine, plus words (`also`) for what the searches cannot state, such as a map to
orthologs or a saved strategy. The genes of the thread's open study analysis are one search of
the plan (`analysis_cut`: a label, and the volcano cut of a completed compute or none for the
subset's genes). Code writes that search from the analysis through the export `create_eda_step`
makes (`ai/tools/standalone/analysis_offer.py::offered_step`, without the check of what the subset
rests on, which the export makes when the row is clicked), and it is counted like any search; no
analysis open, or a cut that keeps no gene, is refused. The cut is the plan's only search, or the
right input of the plan's top combine in a plan without `onto_strategy`; any other place is
refused with the plans that work, and so is a cut alone with no `onto_strategy` while the thread
holds a strategy, since the export joins a strategy and never takes its place. The offer keeps the
analysis id and a digest of what decides the step's genes (`AnalysisCut`, from
`services/eda/steps.py::EdaStepPlan.gene_digest`: the search, the dataset, the subset filters, and
for a compute export the comparison and the cut), so a rename, a starred variable, another
computation or the same filters and values in another order keep the row (`GeneBasis` orders
them). A click mints the step again (`ai/graph/apply_row_node.py`): a changed digest or another
analysis refuses the row with "the open analysis changed after the row was offered"
(`OfferedReading.changed_cut`), a mint the export refuses (no analysis open, no comparison, a cut
that keeps no gene) refuses it with the export's own reason, an analysis the study service answers
for with a 4xx (deleted, or not this account's) refuses it as "the analysis the row was offered from
can no longer be read", and a service that does not answer or answers with a 5xx refuses it as not
read. The picked plan names the call: `create_eda_step` with no
placement for a cut alone, or `beside_root` with the onto operator, whose opening then asks for no
second combine, or, once the other searches are built, `beside_root` with the top combine's
operator; never the document. Every search a count or
a comparison states passes the catalog check a step write runs (`validate_parameters`), and the
values it returns are the values the report sends. A stated search whose query reads an analysis
document is refused on the shared path (`services/eda/analysis_kinds.py::refuse_an_analysis_search`,
from the search's definition, never passed when the definition does not read); Explore's refusal
points at `analysis_cut` and Build's at `create_eda_step`, or its `replace` placement to recut an
export. The model sends drafts; a proposal is built from a draft only when its shape holds
(`drafted`), and the analysis is read only for a draft nothing else refused. `propose_readings` resolves each search, builds
the plan's `OperationalSpec`, writes the plan from its searches, values and operators
(`domain/strategy/reading_plan.py::reading_label`) under the short title the model gives it,
refuses every problem of every proposal at once, a plan stated twice included, and only then counts each
locally: each search's gene ids are read (up to 50,000) and combined here, so no step is saved on
the site. A search with more ids than the read holds leaves the plan not counted yet. Every
proposal is counted before any is recorded, so a failed call records none. Each proposal is kept
in `StrategyDomainState.offered_readings`, which a new Build request does not set aside.

A plan may start from the thread's current strategy. Its draft names one operator,
`onto_strategy` (INTERSECT, UNION or MINUS), that joins the plan's result to the strategy's, the
strategy as the left input, as a WDK add-step makes the root the primary input. The model never
names a step: the strategy is the one the thread holds, and a plan onto a thread with no strategy,
or with one that returns no genes, is refused. The row keeps the model's title; the
plan line under it and the spec's goal start "The current strategy INTERSECT ...". A ranking plan
is refused onto the strategy, since the strategy's genes carry no weight. It is counted from the strategy's gene ids the thread already records
(`strategy_revisions.root_genes` of the newest revision, when it is the session graph's revision,
read through `services/strategies/turn_genes.py::genes_of_the_strategy`); above the listed cap,
on another revision or with the root unread it is not counted, and no plan search runs.

An Explore turn that parks nothing ends on the same `data-follow-ups` part Build uses
(`domain/follow_ups.py::FollowUpRows.explore_offer` and `offered`, written by the Explore node).
Each proposal of the turn is one `build` row, "Build a strategy from this: <label>", with the
count `propose_readings` measured; a plan onto the strategy is "Build onto this strategy: <label>"
and its row carries the operator, the root step it joins and that step's revision. A click on it
reads the site into the thread first, and when the root is another step or its tree moved since
the row was counted, `FollowUpRow.stale_onto` refuses it as `STALE`, as a step row is refused. The questions the model passed to `suggest_questions`
(`ai/explore/follow_up_questions.py`, one to three) follow as `ask` rows with no count. The
questions are owed: an Explore reply that is not off topic and parks no card is sent back until
the turn has offered them (`ai/explore/explore_agent.py::end_on_questions`, on the one fact
`TurnMarkers.owes_rows` both agents read), and while they are owed the reply is held, not
streamed. Proposals and questions together make at most four rows (`RowOffer`), and a breach is
sent back naming the bound. In the web (`content/parts/DataFollowUps.tsx`) a click on a build
row switches the thread to Build and sends the row.

Build is not bypassed. A clicked build row goes through `apply_row`. A plain build row writes
nothing; a row onto the strategy first reads the site into the thread, as a step row does, and
is refused as stale when the strategy moved. `apply_row` then records the row's reading on the message's turn markers (`TurnMarkers.picked_reading`). That
plan (`picked_offer`) is pinned to the single agent as the plan to build
(`ai/single/agent.py::pinned_picked_reading`, `reading_plan.picked_plan_text`): each search with
its wire values and the structure, with Explore's words after it. A plan onto the strategy is
pinned with the root step the thread holds now, to combine the plan with by its operator and to
keep every step; when the thread holds no strategy any more, the pin says so and builds nothing.
The single agent builds it and checks it with `check_strategy` as any request. Explore writes its exchange and the
researcher's words into the shared state.

# Why

The router was measured on 178 real messages (168 build, 10 explore), 3 runs each, on
2026-11-06. It scored 93.3 percent with identical answers across runs, at 0.14 s median and
about $0.00005 a turn. At the 0.65 floor, 19 of 168 build messages detour through Explore and
9 of 10 explore messages are caught. A detour costs one Explore reply. Each buildable reading in the
reply is a build row, and a click builds it. A missed concept question costs
a strategy built from words no search states.

The measurement used context text built by hand from recorded runs. Production sends
`exchanges_text` and `strategy_line`, which differ in format on card answers, task results
and the strategy line. The set held only 10 explore messages and no help, remember or
off-topic message. The 0.65 floor stands as measured on 2026-11-06 on those 178 messages with
hand-built context. No re-measure is planned, because no set of explore messages written by
testers exists.

A reading is offered as a row and not on a card, so the turn ends with nothing parked. Words
the researcher types instead of a click are a new message, and the mode decides who answers
them.

A resume skips the router because the parked call belongs to one agent's run. Sent to the
other agent, the answer finds no call to resume.

# Rejected

**A build row that builds the plan with no model.** It skips what Build does around a
build: the organism and vocabulary refusals the write tools return, the questions a plan leaves
open, and the `check_strategy` review. Explore runs on the faster tier and does none of them.

**A strategy leaf in the plan's structure.** A leaf kind that names the strategy would let the
strategy sit anywhere in the plan, but `StructureNode` is the build spec's tree too, so every
reader of that tree would meet a leaf that is no criterion. The one operator onto the root is the
shape WDK's add-step has.

**A reading of one search.** Asked for 7-TM proteins with no ortholog in other Diptera on
2026-11-07, Explore handed one search to Build in five of six runs, and Build built that half
in both runs that reached it; one run offered the two halves as alternatives on the card, and one
named a 7-TM search for an orthology filter it did not apply.

**A readings card and a Build it button.** A card parks the turn for an answer, and one
reading needed a second surface, a button, since a card question takes two options at least.
Rows show one reading or several the same way and park nothing.

**A reply that tells the researcher to switch to Build.** The researcher then switched the mode
and had to send a message of their own before anything was built.

**A second assistant for Explore.** A thread belongs to one assistant
(`conversations.assistant_id`), so a hand-over would cross threads and lose the checkpoint,
the model history and the stated words that Build reads.

**A structured Luna call as the router.** It scored 84.6 and 80.9 percent on the same set, at
about 1 s a turn.

**A mode column on `conversations`.** That table belongs to assistant-core, and the runtime
must not learn one assistant's modes. `conversation_modes` is a Strategist table, written by
one validated writer.
