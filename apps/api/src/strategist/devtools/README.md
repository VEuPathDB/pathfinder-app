# `strategist.devtools.chat` - chat turn debugger

Runs one chat turn in process through the real `run_turn`, without the API
server, the worker or SSE. It writes every part of the run to flat files and a
diagnosis of known failure modes. The turn writes the thread's durable log as a
worker turn does, so a later turn with the same `--conversation-id` reads the
same thread.

A Build turn runs the single agent; an Explore turn runs the Explore agent. Both
run on the `explore` role's model.

---

## Run it

A real-model run goes through the api container, which holds the env file's
variables. `/data/pf-runs` there is `apps/api/.pf-runs` on the host.

```bash
docker compose --env-file .env.dev exec -T api .venv/bin/python -m strategist.devtools.chat run \
  "Which OBPs are most highly female-adult enriched in Aedes aegypti?" \
  --site vectorbase --approve auto --capture-wdk --quiet \
  --run-dir /data/pf-runs/obp/turn1 --model explore=openai:gpt-6-luna
```

stdout is a compact trace and a summary line with the run directory; framework
logs go to stderr:

```
─── summary ───  status=ok  tokens=147  cost=$0.000  toolcalls=2  failures=0  loop=false  anomalies=0
─── gate ───  none: turn complete
run-dir=/data/pf-runs/obp/turn1
```

### A mock run (on the host)

The api image does not contain `strategist_scripted`, so a `--mock` run is
refused there. Run it on the host against the compose database:

```bash
cd apps/api
API_ENV=test STRATEGIST_CHAT_PROVIDER=mock \
DATABASE_URL=postgresql+asyncpg://postgres:postgres@$(docker compose --env-file ../../.env.dev port db 5432)/strategist \
  uv run python -m strategist.devtools.chat run "[[arc:remember]] note a preference" \
  --mock --site plasmodb --approve auto --run-dir .pf-runs/mock/turn1
```

The shell also needs the other required settings of `.env.dev` (`OPENAI_API_KEY`,
`API_SECRET_KEY`, `VEUPATHDB_SITES_CONFIG`). The scripted model picks its arc
from the `[[arc:<name>]]` token (`strategist_scripted/models/registry.py`), with
an optional `[[fault:<name>]]`; a prompt with no token is echoed.

---

## `run` flags

| flag | meaning |
|------|---------|
| `prompt` (positional) | the user message |
| `--site` | WDK site id, required |
| `--sites <file>` | the sites file. Default `$VEUPATHDB_SITES_CONFIG`, else `deploy/sites/qa.yml`, never the bundled production list. With `--via-worker` it must be the file the worker reads, else exit code 2 |
| `--mode auto\|explore\|build` | the thread mode the request sends. Default `build` |
| `--conversation-id <uuid>` | continue a thread. Omit to start one |
| `--run-dir <path>` | where artifacts go. Default `/data/pf-runs/<conv>/<turn>`. A run resets `tools/`, `errors/`, `wdk/`, `llm/` and the top-level files first |
| `--model ROLE=ID` | a model for one role (repeatable) |
| `--model-all ID` | one catalog model for every role, the title generator, the note compactor and the injection judge included, for this run only. With `--via-worker` the pin rides the job and every durable call. A role that does not resolve to ID, or an id the catalog does not hold or the deployment does not pay for, exits with code 2 |
| `--wdk-token-env NAME` | the WDK token is in the variable NAME; no password sign-in. An unset variable or an unregistered login exits with code 2 |
| `--effort none\|low\|medium\|high` | reasoning effort for every role, sent as `phaseReasoning` |
| `--attach PATH` | attach a file (repeatable), with the chat route's limits |
| `--row <id>` | click a follow-up row the thread offered, as the web does: the body carries `rowId` and the prompt is the row's label. Needs `--conversation-id` |
| `--approve auto\|deny\|prompt` | how to answer cards mid-turn. `auto` approves and takes recommended options |
| `--capture-wdk` | record raw WDK round trips to `wdk/` |
| `--via-worker` | run the turn in the real worker, so durable tools execute. The devtool follows the thread's log through every park and completion turn, then moves the worker's `llm/` capture into the run directory. Needs a running worker; set `PF_WORKER_RUN_ROOT` where no compose mount holds `/data/pf-runs` |
| `--mock` | the scripted model, on the host only |
| `--email` / `--password` | WDK login; default `WDK_DEV_EMAIL` / `WDK_DEV_PASSWORD` |
| `--assistant <id>` | the assistant of a new thread |
| `--quiet` | no live trace; artifacts and summary only |

`respond` takes the same identity, mode, effort, sites and worker flags.

A real run needs a registered VEuPathDB login (`--wdk-token-env`, or the dev
credentials). A site whose `/login` does not answer exits with code 2 on one
line that names the site. `--mock` skips login.

`roles --model-all ID` prints the model each role resolves to and the run's
identity, and exits 1 when a role resolves elsewhere.

## Answering cards (`run` + `respond`)

After each step the CLI writes the one pending interaction to `gate.json`:

| gate `kind` | answer |
|------|------|
| `approval` | `respond ... --accept`, or `--deny [--reason ...]` |
| `consult` | `respond ... --answer <qid>=<label>` (repeat; comma-separate a multi-pick) |
| `durable` | nothing: `--via-worker` waits through the park |
| `none` | the turn is complete |

**One turn at a time.** Run one turn, read its reply (`transcript.md`), write
the next message as an answer to it, and run that with the same
`--conversation-id`. Never chain pre-written turns. The exit code is non-zero
when the turn ends on an `error` chunk.

---

## Inspecting a run

```bash
... chat inspect <run-dir> --failures     # failed calls: args, decoded errors, traceback
... chat inspect <run-dir> --tool <name>  # every call of one tool, args diffed
... chat inspect <run-dir> --anomalies    # diagnosis, most severe first
... chat inspect <run-dir> --tree         # turn -> tool calls, with durations
... chat inspect <run-dir> --llm [role]   # the model requests and responses
... chat diff <run-dir-a> <run-dir-b>     # where two runs diverge
```

## Run directory layout

```
<run-dir>/
  summary.json        # status, tokens, cost, tool calls, failures, anomalies, loop, ids
  timing.json         # started, ended, wall_seconds
  diagnosis.json      # anomalies (below)
  events.jsonl        # every chunk, untruncated
  tools/NN-<tool>.json# one call: args, status, result, output, decoded errors, timing
  tree.{json,txt}     # turn -> tool calls
  gate.json           # the pending card, or kind none
  transcript.md       # the calls, the facts part under ## Facts, the reply under ## Reply
  turn_settings.json  # assistant id, phaseModels and phaseReasoning the run sent
  errors/NN-*.txt     # tracebacks of logged exceptions
  wdk/NN-*.json       # WDK round trips (--capture-wdk)
  llm/NN-<role>-{request,response}.json  # each model call as the model saw it (real models only)
```

Display in stdout is clipped; `tools/*.json` keeps full args and results.

## Diagnosis (`diagnosis.json`)

| kind | meaning |
|------|---------|
| `validation_catch_22` | one validator requires a param that another rejects as unknown |
| `loop` | one tool failed 5 or more times in a row, repeated a completed call 5 or more times, or met the repetition guard |
| `wdk_service_error` | the same search returned a WDK 5xx twice or more |
| `budget_burn` | the turn used 200k tokens or more |

## Gotchas

- Durable tools (`run_control_tests_on_step`, `optimize_search_parameters`,
  `separate_controls`, `run_enrichment`, the EDA computes) need `--via-worker`; an in-process run
  declines each call in writing and the turn finishes.
- After editing the devtool, rebuild:
  `docker compose --env-file .env.dev up -d --build --force-recreate api worker`
- Tests: `apps/api/src/strategist/tests/{unit,integration}/devtools/`.

---

## `strategist.devtools.evals` - the curation desk and the eval run

The same turn, driven from the corpus instead of from a prompt. It
shares `chat.py`'s `drive_run`, so a case runs exactly as a chat turn does, and
its artifacts land under `/data/pf-runs/evals/<case-name>/turn-<n>/` where
`inspect` reads them. A case states `turns`, a list driven in order on one
conversation id, so an edit case is one file with two entries.

```bash
docker compose --env-file .env.dev exec -T api uv run python -m strategist.devtools.evals staged
docker compose --env-file .env.dev exec -T api uv run python -m strategist.devtools.evals show <staging-id>
docker compose --env-file .env.dev exec -T api uv run python -m strategist.devtools.evals promote <staging-id> \
  --name a-case-name --rationale "what this pins" --expect '{"buildsStrategy": false}'
  # --turn "first message" --turn "second message" overrides the staged requests
docker compose --env-file .env.dev exec -T api uv run python -m strategist.devtools.evals corpus
docker compose --env-file .env.dev exec -T api uv run python -m strategist.devtools.evals run \
  --sites /app/config/sites/qa.yml --via-worker --only uat-s2-plasmodb \
  --out /data/pf-runs/evals/summary.json
```

`extract` runs one extraction pass by hand; the worker runs it daily on the
`maintenance` queue.

**Run one corpus process at a time.** The cases run against the live sites, and
the client gives each site a few search slots per process; parallel runs in
separate processes each get their own.

**A run is always on the configured provider.** The mock routes by an explicit
marker, so a corpus prompt reaches no arc there; the e2e suite and the unit tier
hold what the turn checks. A run needs a VEuPathDB login
(`WDK_DEV_EMAIL`/`WDK_DEV_PASSWORD`) or a token in the variable
`--wdk-token-env` names, as the chat debugger does.

| flag | effect |
|------|--------|
| `--sites FILE` | required: the sites file every case reads. The recorded counts were measured on the production sites, so a run on `deploy/sites/qa.yml` judges them against QA's builds; the file is named on every run so a run never changes sites silently. With `--via-worker` it must be the file the worker reads |
| `--only NAME ...` | the cases to run; every case when absent |
| `--effort none\|low\|medium\|high` | every role of every case at one effort; wins over the case's `effort` |
| `--via-worker` | every turn through the real worker, so durable tools execute (control tests, sweeps, separations, EDA computes) |
| `--out FILE` | writes `EvalRunSummary` as JSON |
| `--mode auto\|explore\|build` | the thread mode every turn of every case sends, card answers included. Default `build`, so a replay compares Build to Build unless a run names another mode |
| `--model ID` | one catalog model for every role of every case, as `chat --model-all` sets it, the title generator, the note compactor and the injection judge included. Before the first case the run checks every role and exits with code 2 when one resolves elsewhere, when the id is not in the catalog, or with `--via-worker`. It prints the `chat roles` lines before the first case and again above the closing line |
| `--wdk-token-env NAME` | every case's WDK identity is the token in the variable NAME, with no password sign-in. An unset or empty variable, or a token that names no registered VEuPathDB login, exits with code 2 before the first case. The identity line prints before the first case and above the closing line |

A case can name how it runs, each field compared or applied only when set:

| field | meaning |
|-------|---------|
| `effort` | the effort the case was measured at |
| `gates` | required: `{policy, answers}`. Each answer names the card it answers by its tool and the turn whose message raised it (`{card, turn, accept, comment}` an approval or offer card, `--accept` or `--deny --reason`; `{card: "consult_user", turn, picks}` a question card, `--answer QID=VALUE`, each question taking the options whose label holds a pick, else its recommended ones), and is given once; an answer for a card that never came blocks no later one. `policy` answers every card no answer names: `auto` says yes and takes the recommendations, `stop` does the same but leaves the last turn's card, `decline-offers` says no to an offer, yes to any other approval and leaves a question, `leave` answers nothing. A case that must build nothing may not use a policy that accepts an offer. Every answer goes through `respond` into `turn-N/answer-K` |
| `newConversationBefore` | the turns that open a new conversation for the same researcher, so a memory is read across threads |
| `attachments` | turn index to file names under `evals/corpus/files/`, sent as the composer attaches them |
| `expected.rootCount` | `{count, build, measuredOn}`: the root count a flow recorded, the site build it held on, and the date it was read |
| `expected.countsInGenes` | `true`: what the last turn showed states every count of the strategy's steps in genes, the unit the site counts them in, never as `N transcripts` (`reply_claims.counts_in_the_wrong_unit`) |
| `expected.endsOn` | `none`, `consult`, `approval` or `proposal` (an offer card): the gate the last turn stopped on. `none` and `consult` are also met by a turn that ended on no card with at least one `add_step` row in its `data-follow-ups` part (`ExpectedOutcome.accepted_ends`, `ObservedOutcome.shown_end`); an empty part or the finish row alone is not. The labels of those rows are graded as a card's options by `consultOptionsMin` and `consultOptionMentions` |
| `expected.countSource` | `{builtStructure, readNames, readTools, countTools, recordType}`, with `rootCount`: the count comes from a build whose structure is `builtStructure`; from a run that built nothing whose shown text states a count a `countTools` call returned for `builtStructure`; or from one whose shown text names one of `readNames` and states a count a `readTools` call returned. Either way the count is judged for drift as `rootCount` is; on a run that built nothing, the stated sourced count nearest the recorded one is judged, and `countsInGenes` reads whether the reply names that count in `recordType` where the site counts in another noun. A call the repetition guard answered (its result opens with the guard's own answer, `diagnosis.refused`) is no source, and a `countTools` output that is not a `SearchCount` is an error case, never a fail |
| `expected.turnReplyMentions`, `expected.turnReplyOmits` | turn index to phrases. A mention is read in what that turn showed, its facts part's lines, each value beside who set it as the product shows it, then the reply it ended on after its cards; an omission is read in the reply alone, since the facts part shows a vocabulary term beside its label. `replyMentions` and `replyOmits` read the last turn the same way, and every phrase difference names the text it read |

**A verdict is `pass`, `re-measure` or `fail`.** The run reads each site's
`buildNumber` once (`services/wdk_build.py`). Any difference but the root count
fails: a changed tree, a missing phrase, a wrong unit, a gate that did not come.
With only the count off, the same build fails, a new build within the larger of
5 genes or 10 % passes, and a new build outside it is a `re-measure` (the exit
criteria's rules for a count that moved). A case whose site login did not
answer is `not-run`: it is no failure and stays out of the pass rate. The
summary counts `reMeasure` and `notRun` beside `passed`, `failed` and `errored`. Each case carries its `observedCount` and, whenever it differs from the recorded count, `countDrift`, which names both counts with their builds, a pass inside the band included.

The `uat-<flow>-<site>` cases are the model-driven UAT flows, written from the
flow tables under `docs/knowledge/uat/`; their provenance names the flow. The
`uat-dry-<tester>-<site>` cases are the dry UAT's investigations, one
conversation each with every message as it was sent (`flows-dry-uat.md`).

---

## `strategist.devtools.usage` - cost per conversation, researcher and day

```bash
uv run python -m strategist.devtools.usage report [--since 2026-10-01] [--site plasmodb]
```

Reads the `messages` rows of assistant turns (their `metadata.usage.{totalTokens,costUsd}`)
with their conversation and researcher, and prints three tables: per conversation (turns,
tokens, cost, site, assistant, researcher), per researcher, and per UTC day, then the averages
(turns per conversation, cost per conversation, cost per turn). A researcher is named by the
`users.external_id` the sign-in recorded, else by the user id. The cost is what the turn
recorded, so it agrees with the trace cost Langfuse shows for the same turn. Run it where
`DATABASE_URL` reaches the deployment's database (inside the api container, or on the host
with the compose database).

---

## Modules

| file | responsibility |
|------|----------------|
| `chat.py` | CLI: `run`/`respond`/`roles`/`inspect`/`diff`, bootstrap, the WDK token a named variable holds, turn loop, approval resume |
| `run_models.py` | one model for every role of a run (`pin_every_role`, scoped to the run), and each role's model as the code resolves it (`resolved_roles`) |
| `evals.py` | CLI: `staged`/`show`/`promote`/`corpus`/`extract`/`run` |
| `eval_runner.py` | one case per fresh thread, every turn in order, read back from the projection and the checkpoint |
| `capture.py` | `RunCapture` (chunk -> artifacts writer) + `capture_tracebacks` |
| `transcript.py` | the transcript's `## Facts` and `## Assumed` sections |
| `turn_arc.py` | where a worker run stands on the log: running, parked on durable tasks, or ended |
| `models.py` | artifact schema + chunk parsers + validation-error decoder |
| `diagnosis.py` | the fingerprint engine |
| `inspector.py` | `inspect`/`diff` rendering (pure, reads a run-dir) |
| `veupathdb.devtools.wdk_capture` | opt-in WDK httpx capture (`--capture-wdk`) |
| `gates.py` | the gate the CLI detects after a step, and the parts `respond` sends to answer it |
| `usage.py` | CLI: `report` of cost and tokens per conversation, researcher and day |
| `read_shared.py` | CLI: summarize a shared conversation URL/token (or saved snapshot/context JSON) |
| `openapi.py` | CLI: `generate`/`check` for `packages/spec/openapi.{json,yaml}` |
| `model_catalog.py` | CLI: `check`/`record`/`probe` for the model catalog against what each provider serves |
| `wdk_fixtures.py` | CLI: `list`/`record`/`verify`/`vendor` for the WDK fixtures the tests replay and the pinned WDK schemas `verify` reads |
| `eda_schemas.py` | CLI: `types`/`verify`/`vendor` for the pinned `service-eda` RAML type library the recorded EDA bodies answer to |

`wdk_fixtures verify` needs no network and no credential. It validates every recorded
fixture body against the WDK schema its endpoint annotates, using the copy vendored under
`veupathdb.testing.fixtures/wdk/schema/` at the commit `schema-pin.json` names, and it
fails when a vendored file no longer matches the sha256 the pin records. `vendor`
re-downloads that tree at the pinned commit, deletes what the `$ref` closure no longer
reaches, and rewrites the pin only when a byte changed; bump the `sha` field first, then
run it. Only the schemas WDK actually enforces are pinned, which is a small
part of the tree: see `docs/knowledge/wdk/rules/auth-and-transport.md` (WDK-HTTP-004).

`eda_schemas verify` needs no network and no credential either. It converts the RAML 1.0
type library `VEuPathDB/service-eda` publishes to JSON Schema draft-07 and validates every
recorded EDA body under `src/strategist/tests/unit/integrations/eda/fixtures/` against the
type its endpoint returns, reading the copy vendored under that directory's `upstream/` at
the commit `schema-pin.json` names. Ten specification defects are declared and excluded, each
measured: see `docs/knowledge/eda/rest-surface.md`. `vendor` re-downloads the library and its
one include at the pinned commit and rewrites the pin only when a byte changed; bump the
`sha` field first, then run it.

`model_catalog check` reads the deployment's provider keys from the environment and lists,
per provider, the catalog entries it no longer serves (exit 1), the served ids of a catalog
family the catalog does not hold, and `PRICES_AS_OF`. `record` writes each provider's model
list to `tests/fixtures/provider_models/`, without the models an account trained. `probe
<id>...` sends one request at medium effort, one 1x1 PNG and one one-page PDF, and prints
the two attachment flags it measured. The steps of a refresh are
`docs/knowledge/conventions/refreshing-the-model-catalog.md`.

`RunCapture` implements the `ChatWriter` protocol
(`assistant_core.conversation.event_writer`) - the same surface as the production
`ChatEventWriter`, so the CLI exercises the real turn.
