---
type: Decision
title: Decisions spend is metered as gpt-6-luna input
description: Every Decisions call is sent on the key that pays for OpenAI in the turn, except the turn's router, which runs on the deployment's key, and is charged to the turn as spend outside the Lead, priced as gpt-6-luna input with no output charge; an unmetered transport and a separate price table were rejected.
tags: [metering, decisions, provider-keys, cost]
generated: { by: claude-code/opus-5.5, at: 2026-11-02T00:00:00Z }
status: stable
---

# What was decided

`ai/capabilities/decisions_spend.py::install_decisions_transport` installs, in the api and
the worker, the transport `veupathdb_mcp.catalog.decide` sends through. A live deployment
posts each request with the OpenAI provider `platform/model_keys.py::keyed_provider`
returns for gpt-6-luna: the researcher's live key when one is attached to the turn, else
the deployment's. The turn's router is the one exception: it is sent inside
`decisions_on_the_deployment()` on `platform/model_keys.py::deployment_provider`, charged as
paid by the deployment, and asked only while the researcher's monthly deployment allowance
holds ([a thread answers in Explore or Build](a-thread-answers-in-explore-or-build.md)). A
mock deployment asks no decision: its transport is `strategist_scripted.decisions.no_decision`.

Each answer's usage (input tokens, cache reads, cache writes) is priced by
`RunPricing.of_id(DECISIONS_MODEL)` (`ai/capabilities/metering.py`) as gpt-6-luna with no
output tokens, and handed to `report_spend` with the payer the request was sent under. The
spend scope that holds it (`spend_to` in the same module) decides where it lands: the Lead's
node adds it to the turn's capture as spend outside the Lead, the route and Explore nodes
add it to their meters, and all three charge it once through `charge_spend` and count it in
the turn's total. A call outside those nodes lands in the scope the turn runner opens for the
whole turn (`spend_charged_to`), which charges the researcher's rows when the turn ends; a
call in no scope at all is sent, answered, and logged as a paid call outside any spend scope.

A refused or unanswered request raises an error that names the status and carries no
provider body, so a key never reaches a log; `decide` answers None and its caller keeps
its own fallback.

# Why

OpenAI prices Decisions on gpt-6-luna as uncached input at $0.10 per million tokens, with
gpt-6-luna's cache read and write rates and no charge for output. The catalog already
holds those rates, so the price needs no table of its own. The catalog's own Decisions
calls (search candidates, narrowed parameter reads, the order of a vocabulary refusal's
candidates) and the message reading spend on the same key and reach the same rows. A
vocabulary refusal asks at most five choices, and a served tool asks none
([one resolver names a vocabulary entry](one-resolver-names-a-vocabulary-entry.md)).

# Rejected

**The library's own transport.** It posts on the deployment's key from the environment,
so a researcher's key would never pay and the spend would reach no row.

**A Decisions price table.** It would restate the catalog's gpt-6-luna rates and drift
from them.
