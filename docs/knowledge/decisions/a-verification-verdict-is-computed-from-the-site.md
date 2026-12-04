---
type: Decision
title: A verification verdict is computed from the site
description: Every check runs a fixed set of typed checks over the strategy as the site holds it, one per typed requirement kind and per step property, and the verdict is success exactly when none of them fails; the checker model only reads sample records and writes notes. A model-judged verdict, with model-written requirement rows that became failing gaps, was rejected because it called correct answers unmet.
tags: [verification, evidence, wdk-alignment, requirements, trust]
generated: { by: claude-code/opus-5.5, at: 2026-10-27T00:00:00Z }
status: superseded
supersedes: verify-reviews-the-intent-the-genes-and-the-sources.md
---

> Superseded by [the single agent is the only Build agent](the-single-agent-is-the-only-build-agent.md): the pipeline this decision governed is deleted.

# What was decided

`run_verification` (`ai/lead/verify_dispatch.py`) runs the checks in code
every time, before the checker model runs (`ai/lead/verify_checks.py::site_checks`).
Each check is a `SiteCheck` (`domain/site_checks.py`): a kind, the subject it
checks, `pass`, `fail` or `unchecked`, and the site's answer as evidence. The
review on the digest and on the evidence card carries them as `checks`.

| Kind | What the site answers |
|---|---|
| `step_valid` | the `validation` WDK states on each step of the strategy read |
| `bound_values` | each step's `searchConfig` against the values the build pushed, a countOnlyLeaves parent as the leaves the push sent for it, in the wire form and the decoded form, and a phyletic expression in [its parsed form](a-held-expression-is-compared-by-its-parsed-form.md) (`held_values.values_the_site_holds_otherwise`); a bound name the site holds no value for fails; a search definition or a value the site did not read or decode is `unchecked` (`site_unanswered`) |
| `combine_counts` | each boolean combine's `estimatedSize` against its inputs': an intersection at most the smaller, a union between the larger and the sum, a minus at most the input it keeps |
| `result_count` | the root's `estimatedSize`; a root of no record fails |
| `organism` | the root's `organism` column counted by value over the whole step, against the organisms its WDK-marked organism parameter selects (`extract_output_organisms`); a requirement whose site entry is a selected organism carries the same result, and one with no entry is `unchecked` ([a requirement carries a typed value of its kind](a-requirement-carries-a-typed-value-of-its-kind.md)) |
| `record_type` | the root's `recordClassName` for an `answer`, or every step's for a `through`, equal to the requirement's typed record class (`gene` is also answered by `transcript` and `sequence`); with no value, `unchecked` ([a record type's role is read with its class](a-record-types-role-is-read-with-its-class.md)) |
| `expression_fit` | the first groups of a phyletic step judged against the expression as the site reads it |
| `tally` | a column tally this turn recorded on a step of the strategy, held as the recorded result |
| `records_read` | the record reads the checker tried in this dispatch (`get_sample_records`): `pass` when one answered; `unchecked` (`site_unanswered`), failing `success`, when every read it tried got no answer; `unchecked` (`no_check`) when it read none |
| `statistical_threshold`, `fold_change`, `percentile` | the requirement's typed value against the parameter or the analysis cut a linking criterion names (`value_grounding`, `fold_grounding`), whose values `bound_values` holds to the site; a significance whose statistic differs from the one the site's parameter names fails; with no such link `unchecked` (`no_value_to_compare`), with no value `unchecked` (`untyped`) ([a requirement carries a typed value of its kind](a-requirement-carries-a-typed-value-of-its-kind.md)) |
| `count` | the bound against the number the linked parameter holds, or against the step's own count when the link names the result size (`link_grounding`); else `unchecked` (`no_value_to_compare`) |
| `ortholog` | the organisms against those the linking transforms target: every asked organism is a target, and any other target is an organism a step that is no transform runs on (the return of a round trip), then a stated synteny against the transform's `isSyntenic` (`yes` for syntenic, `no` for any ortholog); no linking criterion `unchecked` (`no_step_states_it`), no linking transform with organisms, or a stated synteny no linking transform sets, `unchecked` (`no_value_to_compare`) |
| `text` | the phrase against the linked parameter's value: equal for an exact phrase, every word held otherwise; no linking criterion `unchecked` (`no_step_states_it`), no linked parameter `unchecked` (`no_value_to_compare`) |
| `property` | passed by the linking step, shown "answered by step" and its title; no linking criterion `unchecked` (`no_step_states_it`) |
| `untyped` | no typed value: `unchecked` (`untyped`) |
| `data_type` | the requirement's typed data against what the site marks each linking criterion runs on (`DataMarks.run_on`, `constraint_grounding`); with no linking criterion, no value, or marks not read for its search, `unchecked` |
| `combination` | how the spec grounds the requirement (`constraint_grounding`), whose values `bound_values` holds to the site |
| `comparator` | no deterministic check: `unchecked` |

The verdict is `success` exactly when no check fails, no word a criterion states
is unstated by every search, and the build put every step on the site with
records. The checker cannot write `success`, `disposition`, `reason`,
`failure_cause`, `gaps` or the checks: they are omitted from its schema and set
in code.

An `unchecked` check names why in `why_unchecked`. `no_check` is a requirement
kind or a step property with nothing to compare on the site; it never blocks
the verdict. A requirement the grounding marks `not_verified` is unchecked with
its reason: `untyped` (no typed value), `no_value_to_compare` (no linked
parameter, analysis cut or step count to compare) or `no_step_states_it` (no
criterion links it). It never passes or blocks, and the ledger, the card and the
constraints section show it "not verified"
([an unlinked requirement is not verified and never blocks](an-unlinked-requirement-is-not-verified-and-never-blocks.md));
a hard stated requirement its grounding marks ungroundable or substituted fails
its check (`domain/requirement_checks.py::grounded_check`). `site_unanswered` is a read the site did not answer: the strategy
read, a column read, the organism count, or a count the strategy read leaves
out. Any such check makes the verdict not checked: `success` is false, nothing
fails, the disposition stays `done` with no handoff, the reason says the site
did not answer, no memory is written, and the card and every summary say the
site did not answer instead of a pass or an objection.

`site_refused` is a site that answered the turn's other reads and refused one
reporter it advertises with an HTTP status. The organism count reads
`organism_full`, the column the site's own organism filter counts; the step
column reporter `byValue` answers 500 on `organism` and on `primary_key`
although the record type lists it for both. A refused check never blocks the verdict, and its card
row says the site refused the count. Only a transport failure, a timeout or a
lost strategy read is `site_unanswered`. A root of at most `PAGED_RECORDS`
(2,000) records is counted from one page of its standard report by
`organism_full`, the genome name in full, under the view filters the step's
own count uses (`representativeTranscriptOnly` on a transcript step), so the
total is the root's count (`services/experiment/paged_tally.py`); the column
reporter is not sent. A larger root is counted by the column reporter on `organism_full`. A
server error from a reporter is held per site and reporter for
`REFUSAL_LIFETIME_SECONDS` (one hour) in the process
(`services/experiment/reporter_refusals.py`), and while it is held no turn
sends that reporter to that site; the check is `site_refused`.

The checker's remaining part is optional: it samples the root, reads up to
eight gene records and may cite sources; its prose and its sampled genes are
notes. The output validator still refuses a sampled gene, a source or a count
no read of the turn returned.

A stated requirement that a criterion of the spec answers (`Criterion.answers`,
a link that is not a result size) is decided for each sampled gene by the steps
that hold it, never by the checker (`ai/lead/sample_by_steps.py`,
`domain/step_membership.py`). The work order lists each such requirement with
its steps, and the checker judges a gene from its record only on the others.
A sampled gene is in the root's answer, so the combine tree implies most of it
with no read (`implied_holdings`): the gene is in every input of an INTERSECT
on the root path and in the kept input of a MINUS, out of its subtracted input,
and out of every branch of a UNION that is subtracted. A transform or a
colocation stops the walk, since its input holds other records. Only a step
the tree does not settle, a branch of a UNION the gene reaches, is read, once
per verdict for all sampled ids, by listing the step's ids
(`services/evidence/step_answers.py`, the read `read_step_ids` makes). A
branch above 5000 records is not listed: its requirement is left to the
checker, and each row says so. A requirement is met as the strategy's own
operators combine its steps: any branch of a UNION, every input of an
INTERSECT, and absence from a subtracted step. The gene's fit is `no` when one
requirement is unmet, `unclear` when a step was not answered or the checker's
judgement of the rest is, and `yes` otherwise; its `why` names each deciding
step ("In the step 'P. berghei experimentally essential genes' (experimentally
essential)") before the checker's own words. VERIFY writes nothing to the
researcher's account for this.

A stored verdict now lives in `StrategyDomainState.site_verdict`, so a verdict an
earlier build stored under `verification_digest` is dropped on load and the next
check writes it again ([a saved conversation outlives the build that saved it](a-saved-conversation-outlives-the-build-that-saved-it.md)).

# Rejected

- **A model-judged verdict.** The checker chose its checks, wrote a met or unmet
  row per requirement and set `success`, and an unmet row became a failing gap.
  On OrthoMCL the strategy built the 523,795 singleton groups, transformed them to
  proteins, and the turn's tally ranked Brachionus plicatilis first with 18,260;
  the checker still wrote the ranking unanswered, because the ranking came from a
  tally beside the strategy and not from a step. The code then needed a growing
  set of rules to hold the rows to the turn (questions dropped as rows, text
  queries held to the records, record-type rows rewritten), each of them shaped by
  one phrasing.
- **Keeping the rows as notes beside a computed verdict.** A card that shows a
  row "unmet" over a passing verdict contradicts itself in front of the
  researcher.
- **Running the control tests in code.** A control test is a durable job; its
  result stays a caveat, since a missed control measures recall, not whether the
  strategy states the request.
- **Passing a verdict the site did not answer.** With the strategy read lost,
  no check can fail, so a verdict computed from failures alone passes a strategy
  nothing checked. An unanswered read is a typed reason, not a failure, because
  the strategy is not shown wrong either.
- **The checker judging a requirement a step states.** No record field shows
  an essentiality screen or an ortholog outside the gene's own component site,
  and the instructions forbade membership as evidence, so every sampled gene of
  a strategy built from such steps was `unclear` by construction.
- **Reading a large step to test membership.** A conservation step holds
  hundreds of thousands of genes, and a gene of the root is in it by
  construction when the root intersects it.
- **Asking a step's answer for the sampled ids with an id-list intersection.**
  The only served way builds temporary steps and uploads a dataset in the
  researcher's account, which a check must never write; a `primary_key` column
  filter is a 400 (WDK-FILTER-006).
- **Failing an organism requirement whose entry is no organism the strategy
  selects.** An organism a request names can be the target of an ortholog
  pattern and not the organism of the result, so such a requirement is
  `unchecked`.

# What would prove this wrong

`tests/unit/domain/test_site_checks.py` holds each check kind on recorded WDK
bodies, `tests/unit/ai/lead/test_a_verdict_is_computed_from_the_site.py` the
recorded singleton ranking that passes over an objecting checker, a value the
site holds otherwise and a strategy read the site did not answer,
`tests/unit/ai/lead/test_a_second_organism_fails_the_verdict.py`
a step whose organism column holds a second organism and an organism
requirement with no site entry left unchecked,
`tests/unit/ai/lead/test_a_refused_organism_count.py` a refused organism count
counted from the records of a small result by gene, left refused on a large
one and not sent again while the refusal is held, and
`tests/unit/ai/lead/test_verify_dispatch_digest.py` a checker that objects to a
passing check, and `tests/unit/ai/lead/test_a_sampled_gene_fits_by_its_steps.py`
the fits the steps decide: an intersected step and a subtracted step settled
with no read, only the UNION branches listed, a branch over the cap left to the
checker, a branch the site did not list, and a requirement no step states left
to the checker.
