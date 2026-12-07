---
type: Decision
title: An off-topic turn reaches no tool
description: The classification the Lead makes first is what puts a request outside Strategist's scope, and that turn is offered no tool, is pinned a two-sentence redirect and is refused if it answers anyway; the whole-turn ceiling is its only budget. A prompt-only redirect, a pre-turn topic classifier and a token ceiling of its own were rejected.
tags: [agents, intent, scope, budget]
generated: { by: claude-code/opus-5, at: 2026-09-13T00:00:00Z }
verified: { by: claude-code/opus-5, at: 2026-10-05T00:00:00Z }
status: superseded
---

> Superseded by [the tools a turn reaches follow its typed state](the-tools-a-turn-reaches-follow-its-typed-state.md): an off-topic turn keeps its tools and is told to answer in two sentences.

# What was decided

**`off_topic` is load-bearing.** It was a value of `IntentClassification` that
nothing read. Four things read it now, and they are all downstream of the one
call the Lead makes first.

**The tool list is empty.** `intent_gate.apply_tool_preconditions` filters the
offered tools by `OFF_TOPIC_TOOLS`, which holds nothing, so the turn's only
remaining move is its own reply. The two reads a question needs
(`read_ledger_section`, `get_live_strategy_state`) stay on the list for every
other classification.

**The pin adds the redirect to the turn briefing.** `lead_pins.pinned_turn_briefing`
renders what moved on the thread and then the redirect: two sentences, what
Strategist does, an invitation to rephrase, nothing else. The catch-up keeps
its place because one of its sections is windowed on the newest assistant
message (`services/conversations/thread_activity.py`): a task that finished
before an off-topic turn falls out of the next turn's window, so a turn that
dropped the briefing would drop that news for good.

**The reply is bounded.** The off-topic-essay rule of the Lead's turn contract
(`ai/lead/turn_contract.py`, `decisions/one-turn-contract.md`) refuses, once per
turn, a reply that carries a fenced code block or passes
`OFF_TOPIC_REPLY_MAX_CHARS`. A gate cannot compel prose, so the cap is checked
where the prose is.

**The turn has a call ceiling.** The single agent's or Explore's own run makes at most 80
model requests and 80 tool calls in one turn (`lead_usage_limits`,
`ai/lead/turn_budget.py`); compaction bounds its context. From 72 requests or 72 tool calls on,
the `pinned_limit_warning` section tells the model it has 8 tool calls left and must write its
answer now; it reads the same until the limit, so it is appended once. A turn that reaches the
limit ends with `budget_stop_report`. A Build turn's report names the strategy it holds, the
final step's title, count and site link, what this turn wrote (each search step it added that
the strategy still holds, "This turn changed the strategy and added no search step.", or "This
turn changed nothing."), whether the strategy was checked, any open question, and then the
budget sentence, which asks the researcher to say continue after a turn that built or changed
the strategy and to narrow the request otherwise. An Explore turn's report keeps the strategy
line when the thread holds one, says it reached the limit before it wrote its answer, names each
plan it proposed with its gene count (the row under the reply builds it), and asks the
researcher to say continue. A turn stopped at the limit keeps in the thread's history what of
it settled, its own prompt when nothing settled, and its stop reply after them
([a thread carries its model history](a-thread-carries-its-model-history.md)).

**An out-of-scope turn has no ceiling of its own.** It reaches no tool and the
essay rule refuses once, so its run ends after the classification, the reply and
at most one refusal. The whole-turn ceiling above still covers it. The turn
reports what its run spent from the `RunUsage` the run accumulates into
(`_LeadRunCapture.record_run_spend`), so a run that stops before its result
reports its spend too.

**The scope line has one home.** The classifier's own criteria are in the
docstring of `classify_user_intent`, which is what the model reads when it
classifies. The Lead's instructions state the consequence and point at it. The
scope prose is gone from `safety.md`, which the Lead never read; its refusals
stay, because a refusal to run code is not the same rule as a classification
that a request for code is out of scope, and the three phase agents that hold
the write tools read `safety.md` and not the Lead's instructions.

# What was rejected

**A prompt-only redirect.** This is what was there: `safety.md` said "politely
redirect", and the whole Lead answered the turn - every pinned sheet, the
ledger, the full tool list, and the freedom to write whatever it liked. The
request is classified either way, so the classification is free; spending a
strategy turn's context on it after that is not.

**A token ceiling of its own.** Every Lead request reads the Lead's
instructions again, about 28,500 tokens, so the classification and the reply
alone come to about 57,000 tokens. A ceiling of 40000 tokens summed over the
turn's requests is below that floor: the turn replaced every off-topic reply
with the budget sentence, and the sentence named a call ceiling the turn never
reached. A ceiling counted in requests adds nothing to the bound the empty tool
list already sets. Lowering the run's live `UsageLimits` mid-run was the other
way to set one, and it rests on `RunContext.usage_limits`, a field whose own
docstring says to treat it as read-only.

**A pre-turn topic classifier.** A separate model call before the Lead, over
the message alone. It cannot see the thread, and the thread is what decides
these cases: "run it again", "yes, do that", "which of these are kinases" all
carry no VEuPathDB object of their own. `classify_user_intent` runs inside the
turn with the ledger and the pinned state, and it already exists.

**Keeping `classify_user_intent` on the list for an off-topic turn.** It would
let the model correct itself the way a misclassified build does. It also
leaves the loop the empty tool list closes. The correction path a build has is
worth its cost because the alternative is a refusal to do work the user asked
for; here the alternative is one reply the user can answer with a rephrase.

# What is not measured here

The classifier's false-positive rate on real biology prompts. Every test in
this repository drives the scripted model, which classifies by string marker,
so nothing here says how often a real model calls a real question out of scope.
The cost model above rests on that rate being low and on the failure being
cheap (two sentences, one rephrase, nothing built or saved wrongly). The rate
is measured live at acceptance, not by the suite.

# What the reader can check

`tests/unit/ai/lead/test_intent_gate.py`, `test_turn_contract.py`,
`test_turn_contract_correction.py`, `test_lead_pins.py`, `test_turn_budget.py`,
`tests/unit/ai/graph/test_lead_turn_budget.py`, and
`tests/integration/ai/test_off_topic_turn.py`, which drives the real Lead over
the scripted model and reads the two tool calls the turn makes.
