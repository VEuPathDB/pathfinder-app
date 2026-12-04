---
type: Decision
title: An output check refuses at most twice and never on the last answer
description: An output type checks only shape and normalizes what is unambiguous; every judgement on a FRAME, VERIFY or Lead answer is an output check that refuses only for a change the model can make, at most twice per key, every problem of an answer in one refusal, and never on the last answer the run allows; past that it drops what cannot stand and records a typed gap that the Lead, VERIFY and the facts part read. Refusing until the answer is fixed, one bound shared by every check and judgement on the types were rejected.
tags: [agents, frame, lead, ergonomics]
generated: { by: claude-code/opus-5, at: 2026-10-22T00:00:00Z }
verified: { by: claude-code/opus-5, at: 2026-10-22T00:00:00Z }
status: stable
---

> Amended by [the single agent is the only Build agent](the-single-agent-is-the-only-build-agent.md): the Lead, its sub-agents, the ledger and the requirements this page names are deleted, and a Build turn runs the single agent.

# What was decided

**A refusal asks only for a change the model can make.** A check runs only when
its condition can be met. A requirement number is refused as unknown only while the
requirement list holds requirements, and a question with readings is asked for
numbers only then. A report that the site refused a search is checked against the refusals
only when the pass saw one. Each refusal names the field and the change in one
sentence.

**An output type checks only shape.** Types, required fields and enums stay on
the type. What is unambiguous is normalized there: a label, a question and a reply
are clipped to their limits, a question keeps eight options at most, and an
`AskedQuestion` with one option is a question answered in words. A report's `search` or
`site` on a problem that does not take it is dropped, and VERIFY's reason, prose,
lists, row texts, sources and memory drafts are clipped to their limits. A clip
ends at the last sentence end that fits, else at the last word that fits followed
by "...", and never inside a word. Every
judgement is an output check: the reading problems (one reading, readings beside
options, no slot, two alike, more than three), a question that decides nothing
(`hold_the_questions_to_a_dimension`), the report checks (a refusal or a route with
no search or site named), the readings check, the every-genome check, VERIFY's
digest check (a row whose status disagrees with its answer, a source that cannot be
opened, and what no read of the turn holds) and the Lead's turn contract. A column
fit's counts are the runtime's, so the runtime checks they nest where it records
them. `tests/unit/ai/test_an_output_type_checks_only_shape.py` walks every output
type of FRAME, VERIFY and the Lead and fails on any validator that is not a
normalizer, on any functional validator in a field's metadata other than a clip
from `domain/clipped.py`, and on any length or count bound.

**A shape error past the retries is a typed stop.** A shape error cannot be
degraded, so it still spends the run's output retries. A sub-agent run that ends
on "Exceeded maximum output retries" records `PhaseStop` with reason
`output_retries`: VERIFY returns `VerificationStopped` and FRAME its stopped result,
and the Lead answers the turn. When the Lead's own run ends on it, the turn ends
on the facts part (what was built, the counts, the unverified status) and a reply
that says the written answer could not be produced; the error sentence is kept for
real errors. The library raises `UnexpectedModelBehavior` for this and for other
faults with no field that names the kind, so its message is the discriminator, read
in one place (`ai/lead/sub_agent_stops.py::spent_its_output_retries`).

**A stop reply names a model only when a provider call failed.** The exception
that ends a run decides it (`ai/lead/sub_agent_stops.py::a_provider_call_failed`:
`ModelAPIError` or `UnexpectedModelBehavior`), for the Lead's run and for a
dispatch. Any other unrecovered error says the turn stopped on an error, shows the
error beside the reply and offers to start over. The reply never sends the
researcher to Settings for a fault no model caused.

**One budget per key.** FRAME's checks run as one output validator
(`ai/agents/frame_answer.py::hold_the_frame_answer`). Each check returns every problem it
finds as a `HeldAnswer`: the problem, keyed by the check and the requirement, criterion or
parameter it names, and what the check does when the problem is let through. Every problem of
one answer is charged at once on `AgentToolState.answer_ledger`, at most
`ANSWER_REFUSALS_PER_KEY = 2` refusals per key, and one `ModelRetry` names every live one. A
spent key is let through, and each gap is read from the final answer, so a question another
check dropped carries no gap. One cause is one problem: the option check owns an unheld
expression handle, and the readings check skips that question. A key a FRAME tool call of the
same run spent is one `refusal_spent` gap (`RefusalBook.spent_in`); a later success of that call
clears it with its ledger row. The Lead's rules and VERIFY's digest are
charged once per turn per key on `TurnMarkers.answer_ledger` (`TURN_REFUSALS_PER_RULE`). The
Lead's prose faults hold a bound of their own (`TurnMarkers.prose_refusals`), so rules refused
first never leave a reply that cannot render without its correction. No check refuses when the
run context reports the last retry the agent allows (`ctx.retry >= ctx.max_retries`), so the
last answer always stands.

**Past the budget, a check degrades and records a typed gap.** FRAME's gaps are
`FrameResult.gaps` (`PassGap`, one kind per degrade), which the Lead reads with
the result. A report check drops the reports it refuses. A question with a reading
problem, or whose readings the site refuses down to fewer than two, reaches the
card with its text and options alone, the site's first sentence in the gap. A
question whose readings name no stated requirement keeps them, and a pick of one
carries `names_no_requirement`: its caveat and the line VERIFY and the Lead read
say the pick replaces none, so each requirement is judged on its words. Past the budget, or on a second
answer after the one correction, the contract still runs `reconcile` and marks any
mismatch it finds.
A reply to a build no check saw is never a mismatch: the Lead node makes the check
and resumes the Lead once with the verdict, and the facts state any stop; no rule
reads the word in the prose
(`decisions/the-runtime-checks-a-changed-strategy-then-the-lead-answers.md`).
VERIFY takes each unbacked item out of the review
(an unread sampled gene, a source no read returned or that carries no identifier, a
row naming a message the request lacks, an answer naming a step the strategy lacks)
and records it in `VerificationReview.withheld`, which the Lead's ledger and the
evidence card show; a met row with no answer stands unmet. An edit carries FRAME's
gaps on its `EditDelta` as a build does on its result.

# What was rejected

**Blaming the model that produced no part.** A run resumed on an answered card
runs a tool before its model is asked, so a tool's error also comes before any part
of an answer. No part shows only that the model did not speak yet, not that it failed.

**Refusing until the answer is fixed.** A check whose change the model cannot
make, or will not make, then ends the turn on "Exceeded maximum output retries",
and the work the pass did is lost with it.

**One bound shared by every check.** A check that refused first spent the bound
of every check after it, so a second problem of the same answer reached the
researcher as a silent gap. Charging every problem of an answer at once, per key,
names each one while the last answer still stands.

**Judgement on the output type.** A type's validator refuses every answer,
including the last, so two such problems together ended the pass on an exceeded
retry count whatever the checks' bound.
