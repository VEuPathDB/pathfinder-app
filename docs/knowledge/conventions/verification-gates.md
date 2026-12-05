---
type: Convention
title: Verification gates
description: The exact commands that decide whether a change is done in this repository, for the API, the frontend and the shared packages.
tags: [testing, ci, workflow]
generated: { by: claude-code/opus-5, at: 2026-08-09T00:00:00Z }
verified: { by: claude-code/opus-5, at: 2026-08-09T00:00:00Z }
status: stable
---

Gates passing is necessary, not sufficient: see the definition of done in `CLAUDE.md`. These are the commands.

`.github/workflows/ci.yml` runs them in tiers, and the cadence is part of the
gate: the lint tier, `next build`, the API unit tier and the API integration
tier run on every push and every pull request; the full-stack Playwright tier
runs on every pull request and on a hand-started run, never on a bare push.
Nothing runs on a schedule. A hand-started run treats every path as changed and
refreshes the recorded API test durations (the `test-durations` artifact).
`strategist.devtools.split_tests` splits each API tier into groups of whole
test files, the longest file first into the lightest group by those durations,
so each xdist worker imports only its own group's files; the "API groups cover
the suite" job checks that every test file is in exactly one group.
CI makes no live call: every job reads recorded or replayed responses
([CI runs recorded tests only](../decisions/ci-runs-recorded-tests-only.md)).
The full-stack tier reaches live sites, so the repository variable
`E2E_ENABLED` keeps it off until it runs on replayed recordings.

The hooks in `.pre-commit-config.yaml` run the same commands at three stages.
A commit runs only the cheap checks on the staged files: ruff check and format,
prettier and eslint on the staged web and shared-ts files, the punctuation scan
and the test-site scan (`default_stages: [pre-commit]`). A push runs every hook
marked `stages: [manual]` over the files the push changes, through
`scripts/pre-push.mjs`: it reads those hook ids from the config, runs
`shared-ts-openapi` alone first (it rewrites `packages/shared-ts/src/generated`,
which tsc, eslint and vitest read), then starts the rest together and prints
each hook's output whole. pytest takes `-n 4` and vitest `--maxWorkers=3`, so
the parallel jobs fit eight cores. `pre-commit run <id> --hook-stage manual`
runs one of them by hand. `next build`, `pip-audit`, the Sphinx build, both
coverage thresholds and the integration tier run only in CI. Jenkins builds
and publishes `:latest` on every push to `main` without waiting for CI, and its
web image runs `next build`, so a build that fails stops the image either way.

The full-stack tier builds once and runs in shards. `e2e-build` builds the api,
web and wdk-wire images on the Actions layer cache and hands them to the shards as one
workflow artifact, never as a registry tag. `e2e-shard-check` fails when the
tests `playwright test --list --shard i/N` names over every shard differ from
the unsharded list, test for test. Each of the `E2E_SHARDS` shard jobs loads
the images, starts `api web worker` from `docker-compose.yml`,
`docker-compose.e2e.yml` with `--no-build` (the shard polls the api's readiness,
the web root and the worker's heartbeat itself, because the runner's compose
refuses `--wait` on a dependency without a healthcheck), and runs its slice at two
Playwright workers against one worker container at `WORKER_CONCURRENCY` 8: the
only shape [the capacity measurement](../decisions/the-e2e-stack-serves-the-production-build.md)
ran with no failure and no flake. `e2e-merge-report` merges the shards' blob
reports into one HTML report and fails when a shard failed. CI sets
`E2E_SITES=plasmodb,vectorbase`, so every turn-driving test runs once per site.
The stack reads `e2e-sites.yaml`: five component sites copied
from the QA sites file `deploy/sites/qa.yml`, never a production host
([tests run against the QA sites](../decisions/tests-run-against-the-qa-sites.md)).
The stack reaches VEuPathDB only through the wdk-wire proxy, which replays
`apps/web/e2e/wire/` and answers 418 for any request it holds no recording for
([E2E replays recorded WDK](../decisions/e2e-replays-recorded-wdk.md)). Each test
signs its own token with the key the proxy made at start, so no shard holds a
secret, and no trace holds a token that outlives the stack. A local run is
`yarn test:e2e`, which runs `scripts/e2e-wire.sh replay`, and
`apps/web/scripts/e2e-start.test.mjs` holds that Playwright refuses to start
without `wdk-wire` in replay mode; `node scripts/check-wire-recordings.mjs` holds the
recordings redacted and under 40 MB in pre-commit and in CI. A record run on cedar
acts as the registered account, so `scripts/e2e-wire.sh record` runs
`apps/web/scripts/redact-traces.mjs` over its report and test results: a trace
holds the account's token, which cannot be revoked.

# Backend (`apps/api`)

```
uv run ruff check src/
uv run ruff format --check src/
uv run mypy --strict src/strategist/
uv run pyright src/strategist/
uv run lint-imports
uv run vulture
uv run pytest --override-ini "addopts=" --collect-only -q
uv run pytest src/strategist/tests/ -q
uv run python scripts/check_max_lines.py
uv run python scripts/check_weak_assertions.py
uv run python scripts/check_fail_open.py
```

Both type checkers read the tests tree. `[tool.mypy]` and the repo-root
`pyrightconfig.json` name no exclusion for `src/strategist/tests`, so a test
runs under the same rules as the code it tests and a gate is green only at
zero over both.

The two ratchets cover production and tests alike. `check_max_lines.py` fails a
Python file over 400 meaningful lines; `src/strategist/tests/.max-lines-baseline.txt`
records the count each older offender had when the cap reached tests, and a
baselined file fails as soon as it grows past that count. `check_weak_assertions.py`
fails a test whose only assertions pin nothing, suppressed by
`src/strategist/tests/.weak-baseline.txt`. An entry leaves either file when the
file shrinks or the test gains a value assertion; an entry never enters one.

`check_fail_open.py` fails an `except` handler in `ai/`, `services/` or `domain/` that
returns, assigns or passes an empty value (`[]`, `{}`, `""`, `0`, `None`, `False`, `set()`,
also as a keyword of a call and anywhere inside the handler, a conditional return included),
ends in `pass` or `continue`, or logs (through the logger or a helper named for logging) and
falls through with no raise and no return. A handler whose failure value is correct is listed
in `scripts/fail-open-allowed.txt` by its identity, `path:function:caught:default` (`#2` for
a second alike handler in the function), with its reason, so a new handler never inherits an
old line's reason; a line whose handler is gone fails too. `or <literal>`,
`.get(key, default)`, conditional and non-literal fallbacks outside a handler are out of its
reach; the types that carry an unread value (`Unread`, an unchecked `SiteCheck`) hold those.

The collect runs with `addopts` cleared, so it reaches the tiers the default
run deselects. An opt-in tier is invisible to every other command here, and a
tier nobody imports rots into an import error that looks like coverage. The
collect is the only line that reports it.

`vulture` reads `[tool.vulture]` in `apps/api/pyproject.toml` at
`min_confidence` 80, so it reports unreachable code, unused imports and unused
variables and never an unused function. It must run through `uv run` in the
project environment: an older interpreter on `PATH` reports every PEP 758, PEP
695 and `match` file as a syntax error and silently inspects the rest. See
[the pinning decision](../decisions/the-dead-code-checker-is-a-pinned-dependency.md).

`pyright` is not redundant with `mypy`: it catches variance and invariance errors mypy misses. `ruff format --check` is not redundant with `ruff check` either: the two rule sets do not overlap, and formatting drift is invisible to the linter.

`lint-imports` enforces six layering contracts, declared in `apps/api/pyproject.toml` under `[tool.importlinter]`:

1. Transport and AI never import persistence directly.
2. Services never import transport or AI.
3. Persistence never imports services, transport or AI.
4. The science never imports an assistant's composition root.
5. The agent and the jobs reach the evidence producers only through its facade.
6. The application imports no private module of an installed distribution.

The sixth names each library's `_*` modules one by one, because a forbidden
contract matches whole module segments and cannot name a submodule of an
external package. The three libraries are therefore `root_packages` beside
`strategist`, so the gate needs them installed, which `uv sync` gives it.

Domain purity, the integration direction and the MCP server's isolation are no
longer contracts. They are installation facts of `veupathdb-py` and
`veupathdb-mcp`, whose `tests/unit/test_package_boundary.py` suites assert them
per module; see [the client library is a
distribution](../decisions/the-client-library-is-a-distribution.md). The four
`ignore_imports` that let four tool modules annotate a WDK search
definition with a wire model went with them: a third-party module needs no
exemption. The embedding index left with the MCP server, and
`strategist.integrations` with it, so the contract that forbade it and the test
that named the offending module are both deleted; what holds the property now is
`veupathdb-mcp`'s own `tests/unit/test_package_boundary.py`. See [the MCP server
is a distribution](../decisions/the-mcp-server-is-a-distribution.md).

The unit tier refuses every connection made through Python's socket module. An autouse fixture in `src/strategist/tests/unit/conftest.py` installs `refuse_every_connection` from `src/strategist/tests/_support/network_guard.py`, which patches `socket.socket.connect`, `connect_ex`, `socket.getaddrinfo` and the event loop's `create_connection`/`getaddrinfo`, so a stub that no longer covers its seam fails there instead of passing against a live server. The refusal derives from `BaseException`, because every HTTP client here retries under `except Exception` and would otherwise swallow it.

Two limits are worth knowing. The guard runs per test, so anything at collection time is outside it. And a C extension that opens its own socket without going through the `socket` module is not covered.

No test mints a real guest token: an autouse fixture in `src/strategist/tests/conftest.py` installs `veupathdb.testing.hermetic_guest_tokens` for every test that is not `live_wdk`, and a `live_wdk` test mints its guest on the QA site.

A unit test that needs a real connection carries `@pytest.mark.allow_network`. No production test does: the two database-backed ones live in `tests/integration/`, where they belong. A new marked test needs a reason, because the marker is how the guard is defeated.

The integration tier must pass with no VEuPathDB credential and no provider key, because CI runs it that way; `live_wdk` is the only marker allowed to need the credential and `live_model` the only one allowed to need the key; CI skips the tests that ask for the registered account, and `live_model` is deselected by `addopts` so a developer's key in `.env` is never spent by a default run (the pre-release report selects it with `-m live_model`). An autouse fixture in `src/strategist/tests/integration/conftest.py` installs `refuse_veupathdb` from the same module: every other test that opens a connection to a VEuPathDB site host, or a subdomain of one, fails and names itself, whether or not the site would have answered it anonymously. The same fixture clears `WDK_DEV_EMAIL` and `WDK_DEV_PASSWORD` for every test that is not `live_wdk`, because a mocked debugger run signs in when they are set. Such a test serves the read from a recording (`tests/_support/recorded_searches.py`: `serve_recorded_definitions` for the definition reads, `serve_recorded_plasmodb` for a whole mock turn, `validate_against` in `tests/_support/wdk_write_stubs.py` for a write), or carries `live_wdk` when the live read is the point of the test. The local reproduction runs from `apps/api` with no `LANGFUSE_*` or `OTEL_*` in the shell, against a database created for the run, as CI's service container is: the suite builds its tables with `create_all`, which never alters a table that already exists, so a long-lived `strategist_test` keeps the constraints of the release that created it. It moves the three laptop-only files aside for the run and back whatever the result:

```
D=strategist_test_$(date +%s); docker compose --env-file ../../.env.dev exec db createdb -U postgres "$D"; \
H=$(mktemp -d); mv .env "$H/api.env"; mv ../../.env "$H/root.env"; mv ../../ollama_models.yaml "$H/"; \
env WDK_DEV_EMAIL= WDK_DEV_PASSWORD= WDK_TEST_EMAIL= WDK_TEST_PASSWORD= WDK_TEST_TOKEN= \
  OPENAI_API_KEY= ANTHROPIC_API_KEY= GEMINI_API_KEY= OLLAMA_BASE_URL= STRATEGIST_RESEARCH_MCP_URL= \
  API_ENV=test API_SECRET_KEY=test-secret-key-xxxxx-xxxxx-xxxxx STRATEGIST_CHAT_PROVIDER=mock \
  DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/$D \
  uv run pytest src/strategist/tests; \
mv "$H/api.env" .env; mv "$H/root.env" ../../.env; mv "$H/ollama_models.yaml" ../../; \
docker compose --env-file ../../.env.dev exec db dropdb -U postgres "$D"
```

**The model-driven flows are a pre-release report, read by a person, never a
gate.** A real model's answer is not deterministic, and the rule above holds: an
eval is a tracked trend until it has caught a real regression and held stable.
No workflow runs the model, because the run needs a provider key and the
repository is public. Before a release, from a machine that already holds the
deployment's key (the developer machine against the dev stack, or cedar), run
every `evals/corpus/uat-<flow>-<site>.json` case through the real worker:

```bash
cd apps/api
uv run python -m strategist.devtools.evals run --via-worker \
  --only $(ls src/strategist/evals/corpus/uat-*.json | xargs -n1 basename | sed 's/.json$//') \
  --out summary.json
uv run pytest src/strategist/tests/integration/ai -m live_model -q   # the injection judge
```

A case ends `pass`, `fail` or `re-measure`. A `fail` is read, not enforced: the
runner re-runs the case once, and a second `fail` on the same structure is a
finding to record in `docs/knowledge/uat/findings.md` before the tag, or a
recorded expectation to correct. A `re-measure` (a count a new site build moved
outside its tolerance) is re-measured and the case's `root_count` rewritten
with the new build. The summary of the run that preceded a release is kept
beside the run directory; no image build reads it.

Every case line carries a refusal column, `refusals=N (tool, tool)`, and the
summary JSON carries it as `refusedTools` per case and `refusals` for the run.
It counts each agent call that came back as a retry prompt or with
a result that opens with the repetition guard's own answer. The column is read on a `pass` too: a rule that
fires on a passing case shows only there.

What a release's acceptance reads from a corpus run is the triage of every
`fail`, not a pass count. Each failure is classed: fixed by the change under
test, a product defect, model variance the expectation is too rigid for, or a
wrong expectation. The acceptance holds when no failure is a product defect,
every case states its own gate policy (the loader refuses one that does not),
and the run reads `assumed=0`. A failure of the last two classes is a defect of
the case, fixed in the same change: an expectation that pins a cataloged bug's
output, a phrase only the scripted model writes, a later turn scripted on an
earlier turn's recorded count, or a card answered by position. The cases share
one registered account and one Strategist user, so gene sets, memories and
cases from earlier runs are visible to later ones; an expectation never reads a
phrase such state can satisfy.

## The science verifies in two lanes

The WDK rules answer to two suites, and which lane a rule lands in follows from what can falsify it.

**Per-PR, hermetic, hard gate.** Every rule that a pinned response can settle is a test reading a recorded fixture through `veupathdb.testing.wdk_fixtures`, in `veupathdb-py: tests/unit/` when the client alone can settle it and in `apps/api/src/strategist/tests/unit/` when it needs a service. It runs in the ordinary unit tier, needs no network and no credential, and blocks a merge. A rule's `status` line names one of these tests, and `node scripts/check-wdk-rules.mjs` resolves the name and reports how many rules are still unenforced.

The same tier holds the schema half. `wdk_fixtures verify` validates each body Strategist sends or has recorded against the WDK JSON Schema its endpoint annotates, reading the copy vendored under `veupathdb-py: src/veupathdb/testing/fixtures/wdk/schema/`; it is offline, it fails when a vendored file no longer matches the sha256 in `schema-pin.json`, and `veupathdb-py: tests/unit/devtools/` runs it as a test as well as the CLI running it as a gate. Which schemas WDK enforces, and which of its own annotations the service breaks, is WDK-HTTP-004 (`veupathdb-py: docs/knowledge/wdk/rules/auth-and-transport.md`).

**Live, by hand, never in CI.** `pytest -m live_wdk` is the second lane: the same rules against running sites, plus the checks a fixture cannot answer - a search still exists, a vocabulary still carries a pinned term, a sentinel count is still in band, and the pinned fixtures still describe the wire. It reads the QA sites: the root conftest puts `deploy/sites/qa.yml` in force for every test unless `VEUPATHDB_SITES_CONFIG` names another file ([tests run against the QA sites](../decisions/tests-run-against-the-qa-sites.md)). It skips without `WDK_TEST_EMAIL`/`WDK_TEST_PASSWORD` (or `WDK_TEST_TOKEN`), and it runs only by hand (`yarn wdk:live`) from a host that reaches QA, never in a workflow; the monthly refresh of the recordings is run by hand when the user asks. The `apps/api` half of the lane loads site catalogs. A catalog load starts the semantic index sync beside itself and never waits on it, so the lane needs no database: an unreachable one leaves ranking lexical and is logged once. Every resource a live check creates is deleted in teardown: the account is a researcher's own.

```
yarn wdk:live       # run the live lane by hand
yarn wdk:record     # re-record the pinned fixtures from the QA sites
yarn check:wdk-rules
cd apps/api && uv run python -m veupathdb.devtools.fixtures verify   # offline
cd apps/api && uv run python -m veupathdb.devtools.fixtures vendor   # re-pin
cd apps/api && uv run python -m veupathdb.devtools.eda_schemas verify    # offline
cd apps/api && uv run python -m veupathdb.devtools.eda_schemas vendor    # re-pin
```

**A confirmed drift is answered by re-recording, not by editing a fixture.** No fixture is written by hand. `veupathdb-py: src/veupathdb/devtools/fixtures.py` holds the manifest - what to ask, where, which rules read it, and which schema each direction binds - and `record` refreshes the store. Each file carries its own provenance as data: site, method, url, status, content type, and the date it was recorded. Recording acts as the registered test account that `WDK_TEST_TOKEN` or `WDK_TEST_EMAIL` and `WDK_TEST_PASSWORD` name (`veupathdb-py: src/veupathdb/testing/wdk_credentials.py::act_as_the_test_account`), because most service paths refuse a guest; every manifest entry is user-independent, so no resource of the account is addressed.

**A vendored schema is re-downloaded, not edited either.** `vendor` fetches the enforced schemas and their transitive `$ref` closure at the commit the pin names, deletes what the closure no longer reaches, and rewrites the pin only when a byte changed. Moving to a newer WDK is one edit to the pin's `sha` followed by `vendor`; a hand-edited copy fails `verify` instead of passing quietly.

`node scripts/check-test-sites.mjs` holds every test path to the QA sites: it reads every file of the repository except `docs/`, `thesis/`, the ignored local outputs and secret env files, and fails on a production, `www`, `beta`, `auth` or numbered-server host, except in a dataset record link (`/a/app/record/dataset/DS_...`), the form a QA site's own vocabulary gives a hidden `dataset_url`; on a test site whose entry differs from `deploy/sites/qa.yml`; on an e2e service that reads another file; and on a workflow that runs a live lane at all (the `live_wdk` marker, a served `veupathdb_mcp` or the fixtures recorder). Every recording a test reads is a QA recording, and a test whose recording is absent skips with "needs a QA recording: re-record once QA access exists" only while it is missing.

**The EDA fixtures answer the same way.** The recorded EDA bodies under `veupathdb-py: src/veupathdb/testing/fixtures/eda/` are trimmed by hand, so `record` refreshes their provenance rather than their content. `apps/api/src/strategist/tests/_support/eda_fixtures.py` holds the manifest - what to ask, where, and what the stored copy drops - and writes `provenance.json` beside the bodies: site, deployment, method, url, status, content type, body shape and the date. `tests/live/test_eda_fixture_drift.py` runs in the `live_wdk` lane and fails when the deployment's body shape no longer matches what a fixture pins, or when a fixture on disk is not in the manifest. Recording needs the same registered account the lane skips without, and reads the QA sites unless `VEUPATHDB_SITES_CONFIG` names another file. The schema half is `veupathdb.devtools.eda_schemas verify`: it reads the `service-eda` RAML type library vendored under `veupathdb-py: src/veupathdb/testing/fixtures/eda/upstream/`, converts it to JSON Schema, and validates every recorded EDA body against the type its resource declares; it is offline, fails on a sha256 drift from its own `schema-pin.json`, and absorbs only the divergences `veupathdb-py: docs/knowledge/eda/rest-surface.md` records as defects in the spec.

The lane writes `wdk-live-summary.json`: the run's outcomes, a per-site tally, and the drift list. It is the science layer's feed into the observability contract.

**An unenforced rule must say why.** `check-wdk-rules.mjs` fails a rule whose status is `UNENFORCED` and whose block carries no `reason`. A rule with no test and no reason is a claim nobody is checking.

## The logic verifies as a trend, and is promoted to a gate only by evidence

The assistant's evals answer "did this change make it worse at real tasks", and a bad answer is a judgement, not a crash. So the eval lane is not a gate on arrival.

**An eval starts as a tracked trend.** It runs on demand, it writes its result, and a regression in it is read, not enforced. Nothing blocks on it.

**An eval becomes a hard gate only after it catches, or would have caught, a real regression, and then holds stable.** "Would have caught" counts: a case written from a failure already in the backlog qualifies once it is shown to fail on the code that had the bug and pass on the code that fixed it. "Holds stable" means it has not flipped without the assistant changing.

**A flaking gate is demoted or deleted, never suppressed.** No skip mark, no retry loop, no tolerance widened until the red goes away. A gate that cannot decide is answering a question it cannot answer, and it goes back to being a trend, or it goes.

```
cd apps/api
uv run python -m strategist.devtools.evals corpus                 # the cases
uv run python -m strategist.devtools.evals run --out summary.json  # run them
```

The corpus lives in `apps/api/src/strategist/evals/corpus/`, one JSON file per case, each carrying its own provenance as data. A case arrives one of three ways: promoted from the staging queue by `strategist.devtools.evals promote`, written from a cataloged failure in `backlog/`, or written by hand from a UAT flow's table (`uat-<flow>-<site>`, `provenance.reference` naming the flow). No case names a user; see [the linkage decision](../decisions/a-staged-eval-case-carries-its-user-until-promotion.md).

**A case is a thread, not a prompt.** `turns` is a list driven in order on one
conversation id, so a case can pin a state a first message cannot reach: an
edit is a second message over a strategy that already exists. `expected` may
name `stepIdsUnchanged`, read from the persisted strategy's WDK step ids on
both sides of the last turn, and `parameters`, which names per search the
values that search must carry. Every case result also carries the four
distances of [the harness decision](../decisions/the-eval-harness-is-pydantic-evals.md),
on a pass as well as on a failure.

**Every case needs a VEuPathDB login and the model key.** The run drives the
real model, and a case whose expectation names a structure pushes real steps to
the site named in `siteId`. Without `WDK_DEV_EMAIL`/`WDK_DEV_PASSWORD` the run
is unauthenticated, the catalog reads answer 403 and the case reports
`builtStrategy: expected 'true', got 'false'`.

**A run always drives the configured provider.** The scripted provider routes on a token a Playwright spec writes into its message, so a corpus prompt reaches it unmarked and settles nothing; what the script proves belongs to the e2e suite and the unit tier. A case states how it runs: `effort` (the level the flow was measured at; `--effort` on the command line wins), `gates`, and `attachments` per turn. `gates` is required: its `answers` name each card they answer by the card's tool and the turn whose message raised it (a yes, a no with a comment, or the picks of a question card), and its `policy` answers every card no answer names: `auto` says yes to every approval and offer and takes each question's recommendation, `stop` does the same but leaves the last turn's card unanswered, `decline-offers` says no to an offer, yes to any other approval and leaves a question unanswered, and `leave` answers nothing. An answer for a card that never came blocks no later answer. A case that must build nothing may not use a policy that accepts an offer. Each answer writes its own run directory under its turn's (`turn-N/answer-K`). `replyMentions` and `turnReplyMentions` read what the turn showed, the facts part and the reply, and a phrase that joins its right wordings with ` | ` ("PC1 | first principal component") holds when any of them shows, and is omitted only when none does; `replyOmits` and `turnReplyOmits` read the reply alone, since the facts part shows a vocabulary term beside its label by design; each difference names the text it read. `--via-worker` runs the turns through the worker so a durable tool executes.

**A recorded count is judged against the site build.** A case that carries `root_count` (the count, the build it held on, the date read) gets one of three verdicts from `strategist.evals.drift.classify`: `fail` for any difference that is not the count, or the count off on the same build; `pass` for the count off on a new build within `max(5, 10 %)`; `re-measure` for the count off on a new build outside that band. The run writes `EvalRunSummary`: harness, provider, assistant, per-case verdict and named differences, with `re_measure` counted beside passed and failed. It is the logic layer's feed into the observability contract, and the pre-release report reads it.

# The three platform packages

`assistant-core`, `assistant-client-ts` and `mcp-conformance` each run their own
gate set, from their own package root, in their own environment. The commands and
what each one proves are
`assistant-platform: docs/knowledge/conventions/verification-gates.md`.

**Our own MCP server is read by the conformance suite in the live lane.**
`apps/api/src/strategist/tests/integration/mcp/` is marked `live_wdk`, so it
skips without `WDK_TEST_EMAIL`/`WDK_TEST_PASSWORD`. With them, each test session
serves its own `python -m veupathdb_mcp` from the installed release, on a free
port (`WDK_MCP_PORT`) with a service token of its own, catalog refresh and index
sync off, and the PlasmoDB and OrthoMCL catalog snapshots of the installed
release's tag (`_server_process.py`). The process needs the environment's
`OPENAI_API_KEY`: without one, or with the offline test key, the session fails
and does not skip. `STRATEGIST_MCP_URL` names a running endpoint in place of one
the session serves; it then needs `WDK_MCP_SERVICE_TOKENS` naming the value that
endpoint carries, and an endpoint that does not answer fails the session.
`test_conformance_ours.py` runs the suite as its own process against the
endpoint with the WDK-backed account hook, and reads the admission record;
`MCP_ADMISSION_REPORT` names where that record is written. The account hook
compares the whole account across a read-only call, so the run takes the
registered account alone: every `live_wdk` test holds it shared and the run holds
it exclusive, through two file locks in the temp directory that every worker and
session on the host reads (`tests/_support/account_lease.py`). CI holds no WDK
credential, so no workflow runs it: like the WDK lane, it runs on a machine that
holds one, and it never blocks a pull request.

Only warm sites appear in that run's arguments. A catalog read of a site the
container has not loaded builds a per-site index inside a 2g ceiling and the
kernel kills the process, which is a memory decision and not a conformance
result.

# Frontend (`apps/web`)

```
npx tsc --noEmit
npx eslint src/
node scripts/check-boundaries.mjs
node scripts/check-weak-assertions.mjs
node --test scripts/check-weak-assertions.test.mjs
node scripts/check-no-first-nth.mjs
npx vitest run
```

Both checks are green on the trunk, so a red line names the test the change
just added. `check-weak-assertions.mjs` fails a test whose only matchers pin
nothing (`toBeTruthy`, `toBeNull`, `toBeUndefined`); it carries no baseline,
because every web test now states a value. `check-no-first-nth.mjs` fails an
index-based Playwright locator: `.first()` and `.nth()` hide a strict-mode
collision instead of fixing it, so a spec names what it means to click.

**A throwing query is a value assertion, and the checker knows it.** `getBy*`
and `getAllBy*` throw when nothing matches, so `expect(screen.getByText("3.48"))`
already pins `3.48` whatever matcher follows. The rule needs a string or regex
literal as the query's first argument: a variable pins whatever the test
computed, not a value the file states. `queryBy*` returns null and `findBy*`
returns a promise, so both stay weak. That rule is what
`check-weak-assertions.test.mjs` holds, which is why the checker has a checker.

All three run in CI beside `check:boundaries`.

# Mutation testing (`apps/web`)

```
rm -f .stryker-tmp/incremental.json
./node_modules/.bin/stryker run
```

**Delete `incremental.json` first, every time.** The config sets `incremental: true`, and the cache goes stale: it reports mutants that current tests kill as survived. That cost real time once. If a survivor looks impossible, apply the mutation by hand and run the tests before believing the report.

Last full run: 100.00% across the eight `src/state/strategy` modules, zero survivors, zero uncovered.

# Docker

```
docker compose --env-file .env.dev up -d --build --force-recreate api worker wdk-mcp research-mcp web
```

`--force-recreate` is not optional. Without it, `up -d --build` can build a new image and leave the old container running, so you verify code that is not deployed. Confirm by grepping for a new symbol inside the container before trusting a manual test.
