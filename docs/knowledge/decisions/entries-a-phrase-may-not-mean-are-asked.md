---
type: Decision
title: Entries a stated phrase may not mean are asked on the card
description: When a framing pass binds two or more chosen entries of one vocabulary parameter for one stated phrase, and they leave options of the parameter out, one Decisions question on the deployment's key reads whether the phrase names one entry, means all of them, or leaves it open; only a confident "all" keeps the bind, and every other outcome asks the card with the entries as options. FRAME deciding on its own and a word heuristic were rejected.
tags: [frame, lead, consult, decisions, vocabulary, requirements]
generated: { by: claude-code/opus-5.5, at: 2026-11-28T00:00:00Z }
status: stable
---

# What was decided

After each framing pass, beside the operator reading, `ai/lead/frame_dispatch.py::run_frame`
calls `ai/lead/entry_reader.py::judge_the_entries` over the plan. It reads one question per
set of entries `domain/strategy/chosen_entries.py::chosen_entries` finds:

- A multi-pick vocabulary value whose source is `chosen`, so no request message states
  those entries, with two or more entries.
- A pick that leaves options out. A pick that holds every option its parameter offers
  narrows nothing, so the request has nothing to determine and it is not judged. Each bind
  records such a pick as `every_option_taken` from the vocabulary it read, whatever its
  counts (`services/strategies/measurements.py::measure_binding`, through
  `pick_readings.py::every_option_taken` and the same untaken options `options_not_taken`
  counts), and `chosen_entries` reads it. A slow search and a bind whose count did not
  arrive still record it. A pick whose vocabulary was not read records no such fact and
  stays judged: an unread vocabulary is no evidence that the pick narrows nothing. A tree
  vocabulary records none either, since a parent term stands for the options under it, so
  a match of terms against the option list cannot say whether the pick takes every option.
- One stated requirement with a quote, other than an organism or a record type, linked to
  that parameter by `Criterion.answers` (else the one linked with no parameter). The quote
  is the phrase. A lookup query is FRAME's wording, not the researcher's, so it is not the
  phrase.

The question gives the phrase and the entries' labels and offers three choices: the phrase
names exactly one entry (`one`), the entries are the whole class the phrase names (`all`),
or the phrase leaves it open (`open`). Only `all` at or above `ENTRY_FLOOR` (0.8) keeps the
bind. `one` asks too: the card is where the researcher says which one.

Every other outcome adds one binding question to the pass's card
(`chosen_entries.entry_questions`, read by `frame_requirements.questions_for_the_card`):
one `SetValues` option per entry, at most seven, and one that keeps every entry. The pass
ends `needs_user` and the build waits on the card (`build_blocker.CardWaits`).

The call runs on the deployment's OpenAI key and is charged to the turn as paid by the
deployment (`decisions_spend.the_deployments_decisions`, shared with the turn's router).
No deployment OpenAI key, a spent monthly allowance, no answer, a refusal or no answer in
five seconds (`decisions_spend.answered_within`) asks the card. The judgement is kept on
`LeadDeps.judged_entries` by phrase and entries, so a pass that binds the same entries
again in the turn makes no second call. A mock deployment answers `all`
(`strategist_scripted.decisions.every_entry`), so the scripted arcs keep their binds.

# Why

A pass that looked up a concept and bound every entry the lookup matched builds a strategy
over entries the researcher never named. Whether the pass asked or bound them changed
between runs of the same request, so the pass alone cannot decide it. A bind kept on a
wrong reading costs the researcher a strategy they did not ask for; a card costs one
click, so the floor is above the turn router's.

# What was rejected

- **FRAME decides.** The pass that chose the entries judges its own choice, and the same
  request ends on a card in one run and a build in the next.
- **A word heuristic** (a determiner, a plural, a count of entries). The phrase and the
  labels carry the meaning, and a rule on words does not read labels.
- **Asking on every chosen pick.** A single chosen entry, entries the request states and a
  pick of every option make no call.
- **Reading "left out" from the facts the reply shows.** `options_not_taken` is recorded only
  when another reading counts differently, so its absence does not say the pick took every
  option; the measurement records that fact on its own.
