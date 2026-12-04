---
type: Decision
title: An organism requirement holds a site entry
description: An organism requirement's typed value is one entry of the site's organism list, compared by equality wherever an organism is compared, and met only by that entry or entries under it, never by a broader node. The request reader is given the organisms the site lists and the taxa of its organism tree, and writes the name the words mean; code binds that name when it is an entry, asks the card over the entries under it when it is a taxon, and holds no entry when the site lists neither. Settling a Decisions choice at a floor, matching the message's words against the list, keeping the word readings as the comparison, offering the entries nearest the words by spelling, and refusing an ortholog organism the site's own list lacks were rejected.
tags: [requirements, verification, frame, decisions, organisms]
generated: { by: claude-code/opus-5.5, at: 2026-11-03T00:00:00Z }
status: superseded
---

> Superseded by [the single agent is the only Build agent](the-single-agent-is-the-only-build-agent.md): the pipeline this decision governed is deleted.

# What was decided

`OrganismValue` (`domain/strategy/constraints.py`) holds `organism`, one entry
of the site's organism list (`veupathdb_mcp.catalog.list_organisms`, the
leaves of the marked organism parameter of `SequencesByTaxon`). The request
reader is given that list and the taxa of the site's organism tree that hold
two or more organisms (`ReaderInput.organisms`, from
`services/strategies/organism_params.py::listed_organisms`; on a site with no
taxon search, the taxa of its ortho taxonomy). It writes the name the words
mean, copied from the list (`StatedOrganism.organism`), and
`hold_the_intent` checks that name before the thread records the requirement
(`ai/lead/organism_reader.py::named_organisms`):

1. A name that is an entry of the list binds.
2. Else a name that is a taxon of the site's organism tree (its parent entries
   and the genera of its leaves,
   `services/strategies/organism_params.py::site_organism_tree`) names the
   site's organisms under it (`SiteOrganisms.under`). One organism binds.
   Several leave the requirement with no value and the taxon as its requested
   value, and the thread holds the pick (`ThreadRequirements.organism_picks`,
   an `OrganismPick` with every named organism and the first five in the
   site's order as the offer). The next framing pass's card asks "Which
   organism of this site do you mean by ...?", one `SetOrganism` option per
   offered entry, the note as the free-text route; the pass ends `needs_user`
   and no build runs until the question is answered. The pick is not asked
   when a criterion that links the requirement runs only on named organisms,
   by its organism parameter or by the organisms of its dataset
   (`OrganismPick.met_by`, read by `PlanState.organisms_asked` and the card).
   A picked option names the requirement's entry in place, and takes the
   place of each bound organism value that equals the taxon or is an entry
   under it (`organism_restatements`). A plan the
   researcher picks names an open requirement only when its words name one of
   the plan's organisms exactly.
3. A name the site lists as neither leaves the requirement with no value and
   no pick: no card asks, the bind follows the words, and the requirement is
   shown not verified.

No code reads the researcher's words to find an organism. An ortholog's
organisms are the names the reader wrote, a card note binds the organism the
reader read in it from the site's list, a taxon a
pick is shown as is the one an organism requirement states
(`OrganismTree.named`), and a carry binds the entry the carry names when the
vocabulary holds it (`_frame_stated._a_transform_to_another_organism`).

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

**Matching the message's words against the list.** The gate completed a
reading to the entry the message stated whole, read an initial as a genus and
took the one entry that held every stated word in order. Each rule fits one way
of writing an organism and misses the next, and the model that reads the
message can see the list. The reader now chooses from it and code only checks
the choice.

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
recorded lists and the PlasmoDB tree: an entry the reader chose binds;
"malaria", "3D7", "P. falciparum" and a name the list spells otherwise are held
with no entry and not asked; "Plasmodium falciparum" is asked over its 20
entries with Plasmodium falciparum 3D7 first, and the card's answer and the
build hold.
`tests/unit/ai/lead/test_an_organism_is_offered_from_the_sites_tree.py` reads the
recorded VectorBase list and tree: "mosquitoes" is not asked, Culicidae is asked
over its 55 organisms and held by that name, Culex over its three.
`tests/unit/ai/lead/test_a_message_is_read_before_the_lead.py` holds the list
given to the extraction alone.
`tests/unit/domain/strategy/test_a_taxon_the_message_names_takes_its_organisms.py`
holds the listing, `SiteOrganisms.under` and the taxon a requirement states.
`tests/unit/domain/strategy/test_an_organism_a_linked_step_runs_under_is_met.py`
holds a linked experiment on Anopheles gambiae PEST meeting a Culicidae pick and
one on a tsetse fly asking it.
`tests/unit/ai/lead/test_a_picked_plan_names_the_organism.py` holds a species
the picked plan holds a strain of left to the card.
`test_an_organism_is_grounded_by_its_entry.py`,
`test_the_fold_drops_an_organism_universe.py`,
`tests/unit/ai/tools/test_the_organism_the_request_names_is_bound.py`,
`tests/unit/ai/lead/test_a_second_organism_fails_the_verdict.py` and
`tests/unit/services/gene_records/test_read_gene_record.py` hold each comparison.
