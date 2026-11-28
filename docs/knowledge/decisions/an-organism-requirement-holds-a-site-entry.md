---
type: Decision
title: An organism requirement holds a site entry
description: An organism requirement's typed value is one entry of the site's organism list, compared by equality wherever an organism is compared, and met only by that entry or entries under it, never by a broader node. The gate binds the entry the researcher's message states whole, the one the words name exactly, or the one entry that holds every stated word in order; otherwise the requirement holds no entry, and the card asks which entry the researcher means over the organisms the site's tree places under the words, unless a step that links the requirement runs only on those organisms; words that name no taxon and no entry of the site are not asked. Settling a Decisions choice at a floor, binding the reading's words when they are an entry, keeping the word readings as the comparison, offering the entries nearest the words by spelling, and refusing an ortholog organism the site's own list lacks were rejected.
tags: [requirements, verification, frame, decisions, organisms]
generated: { by: claude-code/opus-5.5, at: 2026-11-03T00:00:00Z }
status: stable
---

# What was decided

`OrganismValue` (`domain/strategy/constraints.py`) holds `organism`, one entry
of the site's organism list (`veupathdb_mcp.catalog.list_organisms`, the
leaves of the marked organism parameter of `SequencesByTaxon`). The message reading writes the organism as
words (`StatedOrganism.organism` in `domain/message_reading.py`), and
`hold_the_intent` turns them into an entry before the thread records the
requirement (`ai/lead/organism_reader.py::named_organisms`):

1. The one entry the researcher's message states whole, its genus possibly an
   initial, that the words are or begin, binds
   (`domain/strategy/organism_phrases.py::completed_entry`). The words alone
   never bind: an entry the message does not state goes to step 2.
2. Else the entry the words name exactly, folded as every vocabulary text is
   (`veupathdb.domain.parameters.exact_entry`), binds.
3. Else the one entry that holds every one of the words in order, its first
   word the words' first word (the genus, possibly an initial), binds when the
   message states the words (`organism_phrases.py::entry_holding`): "Trypanosoma
   brucei TREU927" names Trypanosoma brucei brucei TREU927. Words two entries
   hold, such as "Trypanosoma brucei Lister 427", and words with no genus, such
   as "3D7", go to step 4. An ortholog organism is read the same way, and words
   no step names stay as written.
4. Else the words are read as a taxon of the site's organism tree (the
   organism parameter of `SequencesByTaxon`,
   `services/strategies/organism_params.py::site_organism_tree`; its parent
   entries and the genera of its leaves), by steps 1 to 3 over the taxon names,
   and they name the site's organisms under that taxon; words that name no taxon
   name the entries that hold every word in order
   (`organism_phrases.py::entries_holding`). One organism binds. Several leave
   the requirement with no value, and the thread holds the pick
   (`ThreadRequirements.organism_picks`, an `OrganismPick` with every named
   organism and the first five in the site's order as the offer). The next
   framing pass's card asks "Which organism of this site do you mean by ...?",
   one `SetOrganism` option per offered entry, the note as the free-text route;
   the pass ends `needs_user` and no build runs until the question is answered.
   The pick is not asked when a criterion that links the requirement runs only
   on named organisms, by its organism parameter or by the organisms of its
   dataset (`OrganismPick.met_by`, read by `PlanState.organisms_asked` and the
   card). A picked option names the requirement's entry in place. A plan the
   researcher picks names an open requirement only when the words name one of
   the plan's organisms exactly.
5. Words that name no organism of the site, such as a common name the tree
   does not hold, leave the requirement with no value and no pick: nothing the
   site holds is read from them, so no card asks, the bind follows the words,
   and the requirement is shown not verified.

The entry is compared by equality:

- grounding: a criterion whose organism parameter selects the entry realizes
  it; when no step selects the entry and a step selects a node above it (a
  species above a stated strain), the requirement is `substituted`, blocking,
  never met; a criterion that links the requirement and holds a taxon pick
  realizes the taxon;
- the organism check: a requirement whose organisms the strategy selects, by
  the entry itself or under an entry of the organism tree, carries the organism
  check on its own branch. A step that links it is read alone, and a row of
  that step outside the entries of the organism requirements that step links
  fails it (a strain bound as its species), so one step on 3D7 and P01 that
  links both requirements passes each. With no
  linking step, the result must hold records of the entry, and every record must
  be of an organism some requirement names (an organism's entry or an ortholog's
  target), so a UNION of 3D7 and P01, or 3D7 genes with their orthologs in
  P. vivax, passes. One with no entry is `unchecked`;
- FRAME's bind refusal names the entries the live requirements hold
  (`match_exact_option`), and a requirement with no entry names none;
- the organism fold drops a leaf only when its count equals its organisms'
  gene count, so a criterion that links only organism requirements and counts
  fewer genes narrows and stays;
- `gene_record`'s `ortholog_organism` reads the rows whose organism is that
  name; when none is, the answer names the organisms the table holds nearest
  it, led by the one a Decisions choice picks under the turn's words.

# Why

The grounding, the check, the bind refusal and the drop read the model's value
with word prefixes (`stated_organisms`, `names_the_organism`) or the criterion's
text, and the gate rewrote the value by a word prefix (`complete_organisms`). A
value written another way grounded another way. An entry of the site's list is
data both sides hold, so equality decides.

A Decisions choice that settles an entry binds on a guess. On the 229 held-out
rows of the frozen vocabulary set (2026-11-22), binding the choice at a 0.80
floor read 208 right with one confidently wrong binding; refusing every
inexact text with the choice's pick first among the offered entries read 219
right (95.6%, 92.1 to 97.6) with none wrong, because it never binds. Plain rank
order read 197.

# What was rejected

**Binding the entry a Decisions choice settles at or above a floor.** It is the one
route that binds an entry the researcher did not state, and the held-out rows
above hold a confidently wrong binding under it. The organism reader's choice,
its floor and the vocabulary pick card are deleted.

**A fit predicate after the choice, the lower of the two reaching the floor.**
Over the same names it refused no wrong entry, and it refused 7 of the 14 misspelled
names the choice had right (fit 0.09 to 0.42 with choice 0.79 to 1.0). Saying in its
text that spelling does not matter, over 11 of those names, raised 2 and left 5 below
the floor.

**Binding the reading's words when they are an entry.** The words are a model's
reading of the message, and an entry the message does not state, such as a
strain written out for a species, would bind with no check against the
researcher's words.

**Keeping the word readings as the comparison where no value is held.** A
requirement the words decide is exactly one the type did not settle; it is
shown not verified instead.

**Offering the entries nearest the words by spelling, led by a Decisions
choice.** On VectorBase, "female mosquitoes" (read as "mosquitoes") names no
entry and no taxon; `rank_entries` offered four Glossina strains and one Culex
strain, tsetse flies before mosquitoes and no Aedes or Anopheles, and the
choice, asked which one entry the words name, names none for a group. The
offer is now the organisms the tree places under the words, and words that
name none are not asked.

**Refusing an ortholog organism the site's organism list lacks.** The rows of a
gene's ortholog table name the organisms of its ortholog group, which need not
be the site's own, so the table is the list the name is compared with.

# Reopened: a broader node never meets a stated entry

The first version let a step that selects a broader node meet the entry under it:
grounding realized the taxon, and the check passed every row the selection held.
In uat-n4-plasmodb a researcher asked for Plasmodium falciparum 3D7 genes; FRAME
bound the species node Plasmodium falciparum, the strategy returned 174 genes
across the species' strains against 9 for 3D7, and the verdict reported them as
meeting the 3D7 requirement. An organism requirement is now met only when a
step's organism values are the stated entry or entries under it. A node is
broader when, on a step that links the requirement, the organisms the site's
organism tree places under it strictly contain those under the entry
(`DataMarks.taxa`, read from the step's sheet); its name is never compared, so a
clade whose name is no prefix of the entry is broader, and a species node over the
entry's one genome is not.
`tests/unit/domain/strategy/test_a_broader_organism_does_not_meet_a_stated_entry.py`
holds the grounding and the check on those counts.

# What would prove this wrong

`tests/unit/ai/lead/test_an_organism_requirement_holds_a_site_entry.py` reads the
recorded PlasmoDB list (64 entries) and holds the completion, a folded exact
entry, "P. falciparum" asked over the 20 P. falciparum entries with Plasmodium
falciparum 3D7 first, "malaria" and "3D7" not asked, the card's answer and the
build hold.
`tests/unit/ai/lead/test_an_organism_is_offered_from_the_sites_tree.py` reads the
recorded VectorBase list and tree: "mosquitoes" is not asked, Culicidae is asked
over its 55 organisms, Culex over its three.
`tests/unit/domain/strategy/test_an_organism_a_linked_step_runs_under_is_met.py`
holds a linked experiment on Anopheles gambiae PEST meeting a Culicidae pick and
one on a tsetse fly asking it.
`tests/unit/domain/strategy/test_a_strain_missing_a_word_names_its_one_entry.py`
holds the in-order rule on the recorded TriTrypDB, CryptoDB and PiroplasmaDB
lists, and the words two entries hold left unbound.
`tests/unit/ai/lead/test_a_picked_plan_names_the_organism.py` holds the plan's
exact naming and a species left to the card.
`tests/unit/domain/strategy/test_an_organism_completes_to_an_entry_the_message_states.py`,
`test_an_organism_is_grounded_by_its_entry.py`,
`test_the_fold_drops_an_organism_universe.py`,
`tests/unit/ai/tools/test_the_organism_the_request_names_is_bound.py`,
`tests/unit/ai/lead/test_a_second_organism_fails_the_verdict.py` and
`tests/unit/services/gene_records/test_read_gene_record.py` hold each comparison.
