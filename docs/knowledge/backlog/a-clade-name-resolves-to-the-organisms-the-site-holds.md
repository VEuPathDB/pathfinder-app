---
type: Backlog
title: A clade name resolves to the organisms the site holds
description: A request that names a clade for an orthology question, such as genes conserved in Euglenozoa, should become the organisms of that clade in the site's tree; trace one such request on a built strategy, measure which clade names the OrthoMCL tree has no node for, and load each organism's NCBI lineage only if that gap is real.
tags: [agents, orthology, phyletic-profile, site-model]
generated: { by: claude-code/opus-5.5, at: 2026-12-07T00:00:00Z }
status: proposed
---

# A clade name resolves to the organisms the site holds

## What happens

A researcher states an orthology question by clade, not by organism: "of these genes, how many
are conserved in Euglenozoa". On `GenesByOrthologPattern` the agent proposes the included and
excluded species against the search's clade tree and code derives the pattern
([the two species lists are the proposal](../decisions/phyletic-lists-are-the-proposal.md)).
The OrthoMCL taxonomy holds Euglenozoa as a clade (`EUGL`), so that name should resolve with
the data the site serves. No run of such a request on a built strategy is recorded, so whether
it resolves is not known. The OrthoMCL tree is coarse: a clade it has no node for cannot be
picked as one entry, and which names researchers use fall in that gap is not measured.

## Done when

1. One request of that form is run on a built strategy with the pipeline debugger, on a QA
   site, and what the agent did is recorded. A failure in it is written under the six bug
   headings and fixed.
2. A list of the clade names a researcher uses for the organisms VEuPathDB holds is checked
   against the OrthoMCL tree, and the names with no node are recorded.
3. If that list is not empty, each OrthoMCL organism's NCBI lineage is loaded into the tool
   server's catalog from data VEuPathDB serves, and a clade name outside the tree returns the
   organisms under it for the same search. If it is empty, this item is removed with the
   record of the check.
