---
type: Decision
title: An assumed value is recorded, not narrated
description: Every bound value records who set it (stated, chosen, default, card or held), decided by the tool from the typed requirements FRAME links, the sheet and the card; a chosen value is rendered as a non-blocking constraint instead of appearing once in the reply's prose.
tags: [agents, frame, parameters, ledger]
generated: { by: claude-code/opus-5, at: 2026-08-30T00:00:00Z }
verified: { by: claude-code/opus-5.5, at: 2026-09-30T00:00:00Z }
status: superseded
---

> Superseded by [the single agent is the only Build agent](the-single-agent-is-the-only-build-agent.md): the pipeline this decision governed is deleted.

# What was decided

Every value a criterion binds is a `BoundValue` that carries who set it:
`stated` when a requirement the request reader typed, and that the criterion
links to the value's parameter through FRAME's `answers`, has a typed value the
value equals (`value_source.stating_requirement`, which grounds the requirement
against that one link with `constraint_grounding.grounded`, so the comparison
is the one the requirement check makes); a requirement of no typed kind
(`property`, `untyped`) states the value its link names, since FRAME's link is
the claim. `card` when an answered card set it, `default` when it is unset and
no requirement states it, and `chosen` otherwise. No rule reads the
researcher's prose for the value's words or labels. A typed gene id list
(`_frame_datasets.with_typed_ids`) is stated when the reader named every id
(`AgentToolState.named_gene_ids`). A stated value whose requirement's quote
sits inside a span the request reader read as alternatives, beside the quote
of another requirement, is `chosen` while the spec states fewer of those
requirements than the span offers (`BoundValue.choice`, judged over the whole
draft by `value_choice.choices_judged` and `spec_judged`). `value_source.py`
alone mints a stated source: `value_source` and `stated_source` return a
`StatedSource`, and `BoundValue.sourced` refuses the bare "stated". A value is unset when it is a
site placeholder (the radio-off value `N/A`, an example text such as
"(Example: chr22)") or equals the parameter's `initialDisplayValue` (or WDK
supplied it). A placeholder is never stated.

The values a bind records are what the parameter's declaration reads from the
model's native statement, under the values bound before it
([a value is read by its parameter](a-value-is-read-by-its-parameter.md)); a
filter value is the clauses its facets bind
([a filter clause is bound by its facet](a-filter-clause-is-bound-by-its-facet.md)).
A statement the declaration cannot read is refused and records nothing.

A `BoundValue` is built once, by `operational_spec.bind_values(values, source,
sheet, basis)`, from the parameter sheet the site publishes: `display_name`
from the sheet, `label` from the vocabulary (a pick's displays, a filter
clause's field, the organism a species code names), `placeholder` from
`ParameterInfo.is_placeholder`, and `at_default` when the value, read in its
own kind, is the published initial value. The bind, the hydration and replay
of a strategy that already exists, the fold (`BoundValue.carried`) and the
separation card all build through it; `read_again` reads held values on a
sheet through it and keeps who set each. No consumer holds a rule of its own:
`text_query` is a free-text class with neither `placeholder` nor `at_default`,
`measure_binding` gives a placeholder and an unset text no other reading, the
organism check of a search choice reads `unset`, and the facts row reads the
label and the placeholder from the value. A sheet read under the bound values
is never the sheet a value is judged against: WDK answers every sent value as
its `initialDisplayValue`, so plasmodb GenesByText read under
`text_expression = "cysteine-rich protein"` answers that text as the initial
value, where the published sheet holds `*reductase`.
`sheet_params.vocabularies_under` takes only the dependent vocabularies from
such a read into the published sheet, for a bind and for a step that hydration
or replay reads under its own parents, and `get_parameter_options` sends no
value of the parameter it reads, so the initial value it answers is the site's. A value at its initial value
that no requirement states is the site's.
An organism pick whose organisms are every leaf of a taxon a message names whole
is stated (`_frame_sources.stated_by_their_taxa`, `named_taxa.OrganismTree`). A
taxon is a parent entry of the organism tree or the genus its leaf labels begin
with, since a tree can hold a genus only under its family (piroplasmadb holds
Babesia under Babesiidae). `BoundValue.taxon` holds the taxon and its organism
count, and the facts row shows it ("Organism: Babesia (10 organisms)"). A longer
entry the message names at the same words, a species, names that entry and not
the taxon. A parameter whose
`site_set` is true (read-only, or hidden)
has the source rule `site`: its value is `default` whatever a message holds.
`set_criterion` decides the source from that data;
the model never declares it. A value read from a strategy that already exists
(a hydrated spec, an outside change replayed) is `held`: the strategy holds it
and nothing records who set it, so it is neither called stated nor a caveat. `basis` holds the quote of the requirement that states a stated
value, the reason FRAME gave in `why` for a chosen one, and the option id for a
card value. `Criterion.defaulted()` is derived from the sources, so no list of
defaulted names is stored beside the values.

The ledger's constraint section renders each chosen value as a `Constraint`
with `source = assumed`, `hard = False` and status `grounded`, its basis as the
note, so the Lead names them from the ledger and the user can override any of
them by stating the value. A default or chosen value whose measurement shows
another reading counts more genes is an `AssumedValueCaveat` of the check,
and one whose other reading did not arrive is an `UnmeasuredValueCaveat`, which
says the value's effect was not measured, so a default is never silent. That
holds for a number, a phrase and a species reading; another option of a pick or
a filter whose count the site refuses is no reading and makes no caveat, since
a choice caveat needs a differing count and a missing count is silence. A
binding whose own count did not arrive records each default or chosen value
that way too. A binding's own count that did not arrive in time stays bound
with no count. A count the site refuses with an error status (a 5xx on the
search's own report at the bound values) refuses the binding with that
status, as a 422 on its values does: the criterion is counted before it is
recorded, so a refused count records nothing and a re-bind leaves the held
binding in place. A default or chosen pick names the options of its vocabulary it
did not take, as a `ChoiceCaveat`, only when the choice changes the count: a
single pick is counted at up to `COUNTED_OPTIONS` other options, the site
default first, and a multi-pick at its site default or, when it holds that
default, at every option, its loosest bound. An option the site does not
count records nothing; a pick with one option names nothing. A
tree pick records that options not taken do not apply, since a parent term
takes the options under it.

Once a binding counts, `set_criterion` measures each default or chosen value
against another reading, each read once per turn and site: a number at its
published bounds (zero where the site publishes none), keeping the reading that
counts more genes; a quoted word in its wildcard form, and a quoted or
multi-word phrase in the site search, for the search the site search hands its
record type to; a species group required in every member against at least one;
an excluded species list against no species excluded; a pick or a filter
against the site's default, when it differs. Each parameter class names its
rule in `PARAMETER_RULES`, which is total over the kinds WDK publishes: a date,
a dataset, a step input and the derived profile pattern record why they have
no reading, an unquoted single word and a search the site search does not
read record the same, and a parameter whose `site_set` is true (read-only or
hidden) is the site's to set, so nothing is measured. A hidden parameter is never a choice, with or without a
vocabulary: the website draws no hidden group and sends each hidden value from
its default or the saved step, and the sheet lists no hidden parameter
(veupathdb-mcp 0.2.0b40). A count
the service fails to answer (a 5xx) is recorded with no count.
An unquoted text is also counted with each operand of several words quoted
(`TextExpression`), recorded as a `phrase_reading`; the operator words `AND`,
`OR` and `NOT` and a wildcard word stay outside the quotes, and a text its
writer grouped has no such reading. The site matches any word of an unquoted
text, so the clause and the `PhraseCaveat` show the bind's count as the words
reading beside the phrase reading ("as any of its words: 4,497 genes; as the
phrase: 0").
A default or chosen quoted text, on the search the site search hands its record
type to, is also counted with the quotes around each phrase of several words
removed (`TextExpression.words_reading`), recorded as a `words_reading`: the
clause shows the bind's count as the phrase reading beside the words reading
("as the phrase: 1 gene; as any of its words: 12"). Every reading of a text is
derived from the bound text alone; a requirement phrase is never counted as a
reading.
When a requirement the thread holds is a `text` value the reader marked `exact`,
the word reading of that phrase is not a choice: `set_criterion` and the Lead's
count and membership reads refuse a free-text term that holds the phrase
unquoted, and name the quoted term (`text_expression.unquoted_phrase_refusal`).
The check compares the typed phrase with the bound term; no code reads the
message's words for it.
The reads of one bind run beside each other under one budget of their own
(`MEASUREMENT_BUDGET_SECONDS`), apart from the bind's count; a reading that has
not arrived by then is recorded with no count, and no missing count is held in
the turn's cache. A number with no published bound is read at zero whichever
way it bounds: for a parameter that bounds from above that read counts fewer
genes and records nothing, one extra read accepted in place of guessing the
direction from the parameter's name.
Every vocabulary pick records the label its vocabulary gives it, and a pick the
call proposed that has no label is refused with the labels nearest to it. The
per-term `vocabulary_label` measurements and `BoundValue.label` read the same
`value_label.term_labels`, so the row's label is the terms' labels joined. A
filter clause is labelled by the `display` of the facet (`FilterFacet` in
`filter_fields`) whose `term` its field names, and each member value is its own label, since WDK
stores none (WDK-PARAM-014). A phyletic code, in a species list or the
derived pattern, is labelled by the organism the clade tree names it. The criterion records each parameter's display
name, which the caveat, the ledger and the tool's `measurements` clauses name
it by. An exported analysis names its effect-size cut by the label the
compute gave its effect size: the compute stores `effectSizeLabel` in the
volcano configuration of the analysis document, the step carries that document,
and `AnalysisBinding.effect_size_label` is read back from it, so a log2 cut
shows its fold on every turn after the one that computed it. The compute's
direction is labelled by the genes it keeps, named by its groups ("upOnly",
"Genes higher in 24h than in 18h").

A value binds on the scale its parameter names. A display name that names
log2 holds a log2 value, one that names a fold and no log2 holds a fold. A
bound number that is a stated fold-change requirement's cut on the other scale
(a fold cut of 1.5 for a log2 parameter, a log2 cut of 1 for a fold one) binds
converted to the parameter's scale (`fold_grounding.rescaled_cut`, reading the
requirement's typed `cut` and `scale`): `set_criterion` converts the proposal
for the requirements the call links and says so in `corrections`, and
`create_eda_step` converts the cut for the thread's requirements when the
compute's `effectSizeLabel` names the other scale and says so in `guidance`.
No code reads a number or a scale from the message. A log2 value is
written at three decimals, which gives back a fold written with three
significant digits, so 1.5-fold binds at 0.585. That value is stated when a
linked fold-change requirement agrees with it on the parameter's scale. A log2 value shows the fold it stands for as its
label: "log2(Fold Change): 0.585 (1.5-fold)". A bind whose own count did not
arrive takes the count the live strategy holds for its step, so its values
read at that count ("12,318 genes; its other readings: not measured") and not
as unmeasured.

# What was rejected

**A shared unset test each consumer calls.** `value_source.is_unset` existed
and the text query, the measurements, the organism check and the hydration each
called it with the sheet they held; a measurement given the sheet read under
the bound values judged the bound text unset, and a hydrated placeholder was
patched after the value was built. A rule on each caller is skipped by the next
caller, so the sheet facts are fields of the value, set where it is built.

**Passing the published sheet beside the context sheet to each consumer.**
Every consumer of a context read then owns the choice of sheet again. The
context read gives vocabularies only, and the value is judged when it binds.

**Keeping a binding the site refused to count.** The criterion was once
recorded before its count, so a 500 on the count reported the call as failed
while the draft kept a binding the site cannot run, and the build pushed a
step with no count under a root with no count. An expiry says nothing about
the values; an error status says the site cannot run them.

**Trusting the model to convert.** The export tool and the bind once took the
model's number on the parameter's scale. The model passed the researcher's
1.5 for "1.5-fold" on a log2 compute, a 2.83-fold cut, and a loosen fell from
314 genes to 289. The scale is data the site publishes and the unit is in the
researcher's words, so the tool converts; the model's number is only the
number it read.

**The model declares its assumptions.** `set_criterion` used to take an
`assumed` list, one entry per value the model chose. A value the model did not
declare was silent, so the record held only what the model remembered to say.
The source is now decided from the linked requirements, the sheet and the card.

**A defaults-authorisation flag.** The item this closes was filed as "the user
said pick something sensible and nothing hears it". Diagnosis found most of it
was a defect in numeric defaults
([a number's initial value is a default](numeric-default-is-not-an-example.md)),
and the remaining slots now fill from the sheet in the `set_criterion` call
itself. A flag would have gated a mechanism that already runs.

**Filling the slot from a ranked candidate.** The design this was first drafted
against had a resolver that proposed a top candidate per parameter. That
resolver is gone ([one proposer, one validator](one-proposer-one-validator.md)),
so the filling half needs nothing; only the recording half was missing.

**Recording a held value as stated.** A spec rebuilt from the strategy once
bound every value `stated`. A value FRAME chose or the site defaulted then read
as the researcher's after a flushed checkpoint, which hides its caveat.

**Counting "at least one member" as a union of steps.** WDK's profile pattern
is a `LIKE` over leaf codes and states no disjunction, so a union needs a
temporary strategy of one step per member. The census holds every species
present or absent, so the genes with at least one member present are the genes
with no constraint on the group less the genes with every member absent: two
anonymous reports of the same search.

**A wildcard form of a phrase.** The text search reads no wildcard inside
quotes (on giardiadb `"surface* protein*"` and `"surface protein"` both count
21), and an unquoted phrase is already an OR of its words, so only a single
word has a wildcard form; a phrase is compared with the site search instead.

**Reading the value in the researcher's prose.** A value was once stated when
a message held its words as one run, its labels with a word left out or one
letter off, or a one-word default beside a word of the parameter's name. Each
rule broke on another wording and grew a special case for the next one, and
the request reader already types every value it reads. A value is now stated
only by a typed requirement FRAME links it to.

**A hidden parameter with a vocabulary is a choice.** Taken from 0.2.0a32 and
reversed with veupathdb-mcp 0.2.0b40. The website never shows a hidden
parameter: wdk-client's `DefaultQuestionForm.tsx` draws no group whose
`displayType` is `hidden`, and `extractParamValues` fills each hidden value
from the URL, the saved step or `initialDisplayValue`. A hidden `channel` set
to its other entry made QA plasmodb answer 500
(`GenesByRNASeqpfal3D7_Bartfai_time_series_rnaSeq_RSRCPercentile`). A hidden
value now travels at its default, or at the saved step's value when that step
is revised (`spec_diff._change_for` moves no hidden value the spec before it
did not state). The bind's return lists no hidden value, no question holds one
(`card_answers.params_held`), and a card binds none. See
[a parameter the site sets is never asked for](a-parameter-the-site-sets-is-never-asked-for.md).

**The message states a value before the site does.** A read-only
`document_type` "gene" and a site default "any" read as stated because a word
of the message matched them, which hid the "all" reading (1,366 against 560
genes). Who can set a value, and whether it is unset, are decided first.

**Refusing a chosen contrast half.** The declared-assumption refusal on a half
of a reference and comparison pair fired only when the model declared one. A
refusal on every chosen half would refuse a group the request names in other
words than the vocabulary's, so a chosen half is shown with its source instead.

# Anchor

`BoundValue`, `ValueSource` and `Criterion.defaulted` in
`domain/strategy/operational_spec.py`; `value_source` in
`domain/strategy/value_source.py`; `bind_values`, `read_again` and
`BoundValue.unset` in `domain/strategy/operational_spec.py`; `value_label` and
`term_labels` in `domain/strategy/value_label.py`; `get_parameter_options` in
`ai/tools/standalone/catalog_discovery.py`; `vocabularies_under` and
`sheets_under_their_parents` in `services/strategies/sheet_params.py`;
`stating_requirement` in
`domain/strategy/value_source.py`; `grounded` in
`domain/strategy/constraint_grounding.py`; `ParameterRules.source`
and `text_query` in `services/strategies/parameter_rules.py`; `bound_values` in
`ai/tools/standalone/_frame_sources.py`; `assumption_constraints` in
`ai/lead/ledger_sections.py`; `AssumedValueCaveat` in `domain/value_caveats.py`;
`measure_binding` and `TurnCounts` in
`services/strategies/measurements.py`; `default_reading` in
`services/strategies/pick_readings.py`; `PARAMETER_RULES` in
`services/strategies/parameter_rules.py`; the parameter's `site_set` in
veupathdb-py `wdk/wdk_parameters.py`; `vocabulary_labels` in
`services/strategies/value_labels.py`; `UnmeasuredValueCaveat` and
`ChoiceCaveat` in `domain/value_caveats.py`; `with_choice`,
`choices_judged` and `spec_judged` in `domain/strategy/value_choice.py`;
`in_the_sites_scale` in `domain/log2_scale.py`; `on_the_sites_scale` in
`ai/tools/standalone/_frame_sources.py`;
`Criterion.counted_at` in `domain/strategy/operational_spec.py`;
`bound_count` and `record_and_count_criterion` in
`ai/tools/standalone/_frame_count.py`; `measurement_clauses` in
`domain/strategy/measurement_clauses.py`.
Guarded by `tests/unit/domain/strategy/test_a_value_says_who_set_it.py`,
`tests/unit/domain/strategy/test_a_value_is_stated_by_a_linked_requirement.py`,
`tests/unit/ai/lead/test_the_readers_alternatives_decide_a_choice.py`,
`tests/unit/services/strategies/test_every_parameter_kind_is_measured_and_labelled.py`,
`tests/unit/domain/test_a_pick_names_the_options_not_taken.py`,
`tests/unit/ai/tools/test_a_hidden_parameter_is_never_a_choice.py`,
`tests/unit/services/strategies/test_a_choice_is_named_only_when_it_changes_the_count.py`,
`tests/unit/services/strategies/test_a_binding_is_measured_against_its_other_readings.py`,
`tests/unit/ai/tools/test_a_bind_records_its_measurements.py`,
`tests/unit/ai/tools/test_a_refused_count_binds_nothing.py`,
`tests/integration/ai/test_a_bind_is_measured_live.py`,
`tests/unit/ai/tools/test_frame_spec_sheet.py`,
`tests/unit/domain/test_a_log2_value_shows_its_fold.py`,
`tests/unit/domain/strategy/test_an_unset_value_is_the_sites.py`,
`tests/unit/domain/strategy/test_a_bound_value_is_built_with_its_sheet.py`,
`tests/unit/ai/tools/test_a_bound_value_is_sourced_by_its_sheet.py`,
`tests/unit/scripted/models/test_mock_unset_value_arcs.py`,
`tests/unit/ai/tools/test_a_value_binds_in_the_researchers_words.py`,
`tests/unit/ai/tools/test_an_eda_cut_binds_on_the_computes_scale.py`,
`tests/unit/ai/lead/test_the_facts_count_an_unread_bind_at_its_step.py` and
`tests/unit/ai/lead/test_derive_constraints.py`.
