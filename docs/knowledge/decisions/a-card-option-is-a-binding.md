---
type: Decision
title: A card option is a binding, and a requirement has a lifecycle
description: A question card asks the questions FRAME recorded with the options it typed; a picked value is bound into the spec as the card's with no model in between, and a withdrawal retires its requirement, so no check reports it as a gap. A card that offers no choice, or asks what the researcher answered, is never offered, and an option label is never a requirement. Rewriting the card's arguments, free-text options and filing an answered question as a requirement were rejected.
tags: [agents, lead, frame, parameters, verification]
generated: { by: claude-code/opus-5, at: 2026-09-28T00:00:00Z }
verified: { by: claude-code/opus-5, at: 2026-09-30T00:00:00Z }
status: superseded
---

> Superseded by [the single agent is the only Build agent](the-single-agent-is-the-only-build-agent.md): the pipeline this decision governed is deleted.

# What was decided

A question FRAME asks about one parameter (`SlotQuestion` with `criterionId` and
`paramName`) becomes an `OpenQuestion` whose options are `TypedOption`s:
`SetValues` binds wire values on one criterion, `Withdraw` retires one requirement
by its `Constraint.key`, and `Keep` keeps it. `SetOperator` sets the operator of one
combine, named by its criteria
([operators come from FRAME's tree](operators-come-from-frames-tree.md)). No option binds its own label: a
question that binds no slot (the Lead's reply, a FRAME question that names no slot)
is typed with no option and answered in the researcher's words. A slot question on
an open parameter the site offers a vocabulary for offers the vocabulary's values,
whole while they fit a card.
A `SetValues` option's label states what it binds: the parameter's display name,
the value, and the count the site returned at that value when one was measured.
For each requirement the researcher stated that the ledger lists as ungroundable,
the FRAME dispatch adds a `Withdraw` option: on the question of the requirement's
dimension, beside the values the nearest search offers, or on a question of its own,
which also offers a `Keep` option, so a question never offers only to drop what the
researcher asked for. A fold change or a p value an exported analysis cuts at is
grounded, so no such question claims that nothing states it. While the spec binds
no search and holds no analysis, every requirement is provisional and never
ungroundable (`constraint_grounding.ground_constraints`).

A card offers a choice or it is not asked, and the rule is held by the question
types, so no path can build a card that breaks it: FRAME's first pass or its
second, an edit's pass, the Lead's own card and the questions a reply records. An
`OpenQuestion` that offers options offers two at least: the type keeps the first of
two options with one id or one binding, and with fewer than two left it holds no
option, on every validation, so a checkpoint or a ledger reads a stored question
under the same rule. `OpenQuestion.with_options` is the one way to change the options
of a question, because `model_copy` runs no validator. The Lead's `CardQuestion` refuses
a card with one option. A question with no
option is answered in the researcher's words, and a drop offer joins only a question
of its dimension that offers options. An `AskedQuestion` (and so FRAME's
`SlotQuestion`) is a model's answer, so its one option is no refusal: the type reads
it as a question answered in words, and keeps eight options at most. An option spelled as the site's label of a vocabulary term binds
that term, so a slot question whose offered values bind one term offers no choice
and the pass records no question for it. A positive number offered for a parameter
whose display name names the log2 scale is offered in both readings, the fold and
the log2 value, each labelled with the fold it stands for ("0.585 (1.5-fold)" and
"1.5 (2.83-fold)"), so a card over a fold threshold never offers a bare log2
number. The FRAME dispatch asks no question the researcher answered. A requirement
the pass reports as `site_has_no_search`
([a pass names a requirement by its number](a-pass-names-a-requirement-by-its-number.md))
gets the same drop-or-keep question as one the ledger
lists as ungroundable, so a card of the Lead's own about it is refused as a card
that leaves a recorded binding question out. An organism or a record type is a scope
every search runs in, so a report that names it never offers to drop it.
A FRAME question with no option that carries the words of such a requirement is that
drop-or-keep question. It keeps its own prompt, and the card's note takes an answer
in the researcher's words, such as a substitute the prompt offers, and
`questions_that_bind_to_nothing` (`ai/lead/frame_questions.py`) counts it as bound.
A pass whose question binds nothing is told so inside its own run, within
[the refusal bound](an-output-check-refuses-at-most-twice-and-never-on-the-last-answer.md)
(`ai/agents/frame_result_checks.py::hold_the_questions_to_the_draft`).
The FRAME result hands the Lead `cardQuestions`, the card those questions become,
each a `CardQuestion` that carries the dimension its answer states. The
`consult_user` tool's arguments validator refuses a card that does not ask each
recorded binding question with its recorded labels, that offers one of those labels
on a question of the Lead's own, whose own question offers labels that bind
nothing, that asks again a question the researcher answered, or whose own question
with no option asks a dimension a parameter of the spec holds: one a recorded
question states, and the organism while a criterion names its organism parameter. A
question of the Lead's own offers no option, or 'Drop <requirement>' and 'Keep
<requirement>' of a requirement the thread holds, which bind as `Withdraw` and
`Keep`, or, on the dimension other, the readings a framing pass named as its
`chosenReading` (the one it built and each other), which the thread keeps in
`namedReadings`; a value a parameter sets is asked by the pass that binds it. A
picked reading states that reading as a requirement on the dimension other, and is
never recorded as the researcher's words: the pass typed the label, so it is no
free-text option. An answer applies its option before the
Lead reads it: the value is written into the spec as a `card` value whose basis is
the option id, in the kind of the value it replaces or of the open slot it fills
(an `OpenSlot` carries the parameter kind its sheet gives), and the FRAME re-bind
that follows sources it `card` again.
FRAME's `questions_that_bind_to_nothing` refuses a question that names a slot no
criterion of its draft holds, open or bound.

An option binds its value as written, so the value must be one its parameter
takes. `card_answers.option_refusal` runs the binding a pick would run, on the spec,
and returns the refusal when the value does not read in the parameter's kind: a
number, a range or a filter object, or the phyletic grammar on an expression
parameter (`_kind_of` names the kind; a handle is resolved first). FRAME's output check
`hold_an_option_to_its_parameter` (`ai/agents/frame_option_checks.py`) calls it for
each option, with the kinds the draft holds and no read of the site, and sends the
pass back within the refusal bound. Past the bound the question keeps its prompt
with no option, is answered in the researcher's words, and the pass carries the gap
`option_not_a_value`. A reading goes through `hold_the_readings_to_the_site`, which
drops only the readings it refuses. The same call runs when a card is answered, on
the published sheet too, because a stored card predates the check or a sheet can name a
kind the draft does not hold. `consult_user` then binds nothing for that pick, closes the
question and returns the refusal in that answer's `refused`, so the turn goes on and the
Lead reads it as the tool's data, never as the researcher's message. The same prompt is not
asked again, because the question is answered; the next pass words its question
another way.

A requirement the researcher takes back leaves `requirements` for
`retiredRequirements` with a `withdrawn(turn)` or a `replaced(by)` lifecycle, and the
thread derives which from the message: see
[the requirement lifecycle is derived](the-requirement-lifecycle-is-derived.md). An answer in the researcher's words states a requirement on
its question's dimension, which replaces the requirement the thread held on that
dimension when the dimension holds one value. A question an answer settled, on a card or typed, is a question and never a
requirement: the thread keeps it in `answeredQuestions`, and no retired row names it.
A `Keep` answer binds nothing and leaves its requirement open. VERIFY passes the
retired requirements to `check_gaps`, which reports no gap a retired one names, and the ledger derivation drops every row whose key a retired requirement
holds, so a drop that still names it is no ungroundable row. A no on the removal
card that followed takes the message's withdrawals back.

A proposal card's changes are typed the same way: values set on a criterion, or a
criterion added with the search it runs, each with the sentence the card shows. A
change that names no search and no value is refused. A removal is not a proposal
change: the apply path refuses an edit that only removes built steps, so a removal is
the delete card, which lists its cascade, and one approval runs it. The card's
sentences are the Lead's words and are never recorded as the researcher's; the note
the researcher sends with the yes is. A requirement only a card sentence states is
therefore assumed, not stated. Rejected: recording the accepted sentences as the
researcher's message, which put a card sentence into VERIFY's request as a message the
researcher never wrote and filed it as a requirement.

A removal card lists what the removal takes. The delete card's question names
the step; every other step the delete removes rides its own `data-delete-cascade`
part and is listed in full under the question (`approval-card-cascade`), because
a question is one summary line with a length limit. The steps are computed on a
copy of the graph before the card is shown (`delete_rules.delete_cascade`),
never read from the reply. The approved delete computes them again and fails, removing nothing, when
the strategy changed while the card waited and the steps differ from the ones the
card listed (`delete_rules.refuse_a_delete_the_card_did_not_list`).

# What was rejected

**One refusal function that every card path calls.** The one-option card came back
on paths that did not call it: the Lead's card, and a card a second pass built. A
check a caller must remember is a check a new caller forgets; a validator on the
question types runs wherever a card is built.

**Refusing a question with one option on the type.** The refusal fires wherever the
question is next validated, far from what built it: a ledger derived mid-turn ends
the turn, and a checkpoint that holds one refuses the whole thread on load. The
researcher can always answer in words, so the type reads it that way.

**A value check on the option type.** A `SetValues` holds wire strings and no
kind, and a kind comes from the criterion, the slot or the sheet, so a validator on
the type has nothing to read it from. The check at the read of FRAME's result calls
the binding itself, so it cannot disagree with what a pick does.

**Repairing a label into a value.** A label names no filter clause or range, so a
repair is a guess the researcher never sees. The pass offers a value or asks in
free text.

**Rewriting the card's arguments to the recorded options.** The card is drawn from
the tool call's input, which the model wrote, so a rewrite on validation would draw
one card and read another. The validator makes the model's card the recorded one.

**Free-text options.** A label is text the answer carried back as a requirement,
so a picked cutoff reached FRAME as words and the build ran the site default, and a
label such as "Specify an alternative evidence type" became a requirement and a
gap. A typed option carries the value itself, and a question that binds no slot
is answered in the researcher's words.

**Filing an answered question as a retired requirement.** It kept the question off
the gaps, but the facts then showed the card prompt as a requirement replaced by the
card's own option, with a parameter name in it. The question is kept as a question.

**Re-deriving the lifecycle each turn.** Grounded requirements are rebuilt every
turn, so a lifecycle set on them is lost. The retired record is stored on the
checkpointed domain state instead.
