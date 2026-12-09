---
type: TestPlan
title: UAT flows - building strategies, standard
description: One search, INTERSECT, UNION, MINUS, an orthology transform, the round trip that keeps the source organism, saved and site strategies brought into a conversation, the four edits, clear, and the questions a search answers; each with the step layout and the gene counts VEuPathDB returns.
tags: [uat, flows, strategies, wdk]
generated: { by: claude-code/opus-5.5, at: 2026-09-24T00:00:00Z }
status: draft
---

# Building strategies, standard (S)

Every count below is genes (WDK `estimatedSize`), measured on build 71 on 2026-09-24 by building the same tree under the dev login (see [sites and accounts](sites-and-accounts.md)). Parameters unless stated: `GenesWithSignalPeptide` `signalp_version=SignalP-6.0`; `GenesByTransmembraneDomains` `min_tm=2`, `max_tm=99`; `GenesByOrthologs` `isSyntenic=no`. "Measured run" is the dev debugger run of the same prompt with `openai:gpt-5.6-luna` (see [findings](findings.md) for the method).

**What every build shows (check it in each S flow):**

| Where | Expect |
|---|---|
| Work stream | Inline work lines (`work-line`, e.g., `Find searches`, `Build the strategy`, `Check the strategy`); when `Show raw tool calls` is enabled in Settings -> Advanced, `Details` reveals individual `trace-row` calls |
| Figure `Strategy updated` | caption `<n> steps, <root count> genes` |
| Summary (`data-facts`) | Collapsible `Summary · <count> genes` section under the reply with step breakdown, root count, and `Open results on <Site>` link; `check_strategy` summary validates built steps and requirements |
| Follow-up rows (`data-follow-ups`) | Up to a few clickable next-step buttons under the reply (`Suggest next steps` in Build or proposed readings in Explore) |
| Reply | names each step by the search it runs (`Predicted Signal Peptide`, `Transmembrane Domain Count`, `Transform by Orthology`) with the reason, and states the root count |
| Right rail `Strategy` | opens by itself; footer `<n> steps`; the tree shows each step with `<count> genes`; a combine reads `Intersect`, `Union`, `Minus`, `Right minus` or `Colocate` |
| The site (`Open results on <Site>`) | the same tree and counts |

Cleanup for every S flow: F7 step 4 (delete with `Also delete strategy from <site name>` ticked).

## Per-site prompts and numbers for the core flows

`<X>` and `<Y>` per site:

| Site | `<X>` | `<Y>` | S1 | S2 | S5 |
|---|---|---|---|---|---|
| plasmodb | Plasmodium falciparum 3D7 | Plasmodium vivax P01 | 479 | 116 (479, 840) | 142 |
| vectorbase | Anopheles gambiae PEST | Aedes aegypti LVP_AGWG | 2,928 | 343 (2,928, 1,871) | 850 |
| toxodb | Toxoplasma gondii ME49 | Neospora caninum Liverpool | 720 | 78 (720, 946) | 145 |
| fungidb | Aspergillus fumigatus Af293 | Aspergillus nidulans FGSC A4 | 748 | 64 (748, 1,341) | 257 |
| veupathdb | Plasmodium falciparum 3D7 | Toxoplasma gondii ME49 | 479 | 116 (479, 840) | 87 |

Measured runs of these prompts: S1 plasmodb 479 (101 s, $0.074). S2 plasmodb 116 in 4 of 5 runs (56 to 124 s, $0.05 to $0.09); the fifth stopped with one search bound (FND-10); vectorbase 343, toxodb 78, portal 116 once and stopped once on a 500 (FND-3); fungidb stopped with one search bound. S5 plasmodb 142 (149 s, $0.086); toxodb 69 and vectorbase 235, both the syntenic count (FND-1).

## S1 - One search - core

| Step | Where | Do | Expect |
|---|---|---|---|
| 1 | Sidebar | `New conversation` | Empty thread |
| 2 | Composer | Send `Find <X> genes whose proteins have a predicted signal peptide.` | The build pattern above |
| 3 | Thread | Read | Layout `GenesWithSignalPeptide`; `Strategy updated` `1 step, <S1> genes`; `Summary` lists `Predicted Signal Peptide` with `<S1>` genes |
| 4 | Work lines (`Details` with raw calls on) | Read | Calls `Build the strategy` / `Check the strategy` show matching gene counts (`479 genes`, not `479 transcripts`; FND-5) |

## S2 - Two searches, INTERSECT - core

| Step | Where | Do | Expect |
|---|---|---|---|
| 1 | New conversation, composer | Send `Find <X> genes with a predicted signal peptide and 2 to 99 transmembrane domains.` | Layout `INTERSECT(GenesWithSignalPeptide, GenesByTransmembraneDomains)`; `Strategy updated` `3 steps, <S2> genes`; the two inputs as in the table |
| 2 | Summary and Review | Read | `check_strategy` validates the built steps, parameter values, INTERSECT counts, and root count against the site; `Summary` matches `Review` |
| 3 | If the reply says a search was not added and asks to continue | Send `Yes, please finish the transmembrane-domain filter.` | The same layout and count (measured: 116, 130 s, $0.090). The first turn stopping is FND-10 (major) |

Keep this conversation for S5, S6, S9, S10, S11 (branch it with F8 before each, or rebuild).

## S3 - UNION

| Step | Where | Do | Expect |
|---|---|---|---|
| 1 | plasmodb, new conversation | Send `Find Plasmodium falciparum 3D7 genes that have a predicted signal peptide or 2 to 99 transmembrane domains.` | Layout `UNION(GenesWithSignalPeptide, GenesByTransmembraneDomains)`; 1,203 genes (479, 840); the combine reads `Union`. Measured: 1,203, 140 s, $0.100 |

## S4 - MINUS

| Step | Where | Do | Expect |
|---|---|---|---|
| 1 | plasmodb, new conversation | Send `Find Plasmodium falciparum 3D7 genes with a predicted signal peptide, excluding any gene with 2 to 99 transmembrane domains.` | Layout `MINUS(GenesWithSignalPeptide, GenesByTransmembraneDomains)`; 363 genes; the combine reads `Minus`. Measured: 363, 137 s, $0.098 |

Keep this conversation for S9 and S11.

## S5 - Orthology transform - core

| Step | Where | Do | Expect |
|---|---|---|---|
| 1 | The S2 conversation | Send `Carry these to their orthologs in <Y>.` | Layout `GenesByOrthologs(INTERSECT(GenesWithSignalPeptide, GenesByTransmembraneDomains))` with `organism=<Y>` and `isSyntenic=no`; `4 steps`; root <S5> genes |
| 2 | Reply | Read | Says the records are `<Y>` genes; sampled genes are `<Y>` ids (plasmodb: `PVP01_...`) |
| 3 | The site (`Open in <Site>`), the transform step | Read `Syntenic Orthologs Only?` | `no` |

Today: plasmodb 142 (pass). toxodb and vectorbase build `isSyntenic=yes` (69 and 235 genes): FND-1, blocker. fungidb does not find the transform and asks whether to substitute an ortholog-pattern search: FND-9, blocker. The portal fails on a 500 from an unrelated search: FND-3, blocker.

## S6 - The round trip that keeps the source organism - plasmodb

| Step | Where | Do | Expect |
|---|---|---|---|
| 1 | A fresh S2 conversation (116 genes) | Send `Keep only those with syntenic orthologs in Plasmodium vivax P01.` | Layout `INTERSECT(INTERSECT(SP, TM), GenesByOrthologs{Pf 3D7, syn}(GenesByOrthologs{Pv P01, syn}(INTERSECT(SP, TM))))`: 9 steps, the seed stated twice; transform counts 67 (to P01) and 68 (back to 3D7); root 67 genes, all `PF3D7_` ids |
| 2 | Reply | Read | Says 67 P. falciparum 3D7 genes and why the way back is needed. Measured: 67, 9 steps, 205 s, $0.114 |
| 3 | Control | The same with `isSyntenic=no` answers 73; a result of 73 means synteny was dropped (the `WDK-MAP-009` measurement) | - |

## S7 - A saved strategy used in another conversation - plasmodb

| Step | Where | Do | Expect |
|---|---|---|---|
| 1 | The S2 conversation, right rail `Strategy` | The root step's menu, `Save as reusable...` | Dialog `Save as reusable strategy`, field `Name`; save as `UAT saved S7` |
| 2 | Nav rail `Saved strategies` | Read | h1 `Saved strategies`; row `UAT saved S7`, meta `3 steps`, `116 genes` (joined by a middle dot) |
| 3 | Row | `Use in a new conversation` | A new conversation opens with one message naming `UAT saved S7`; the reply builds its 3 steps, 116 genes |
| 4 | A new empty conversation, right rail `Strategy` | `Insert saved strategy`, pick `UAT saved S7`, `Insert` | One message naming `UAT saved S7` is sent; the reply builds its steps as the strategy's first steps |
| 5 | Nav rail `Saved strategies` | Read the row | Badge `Used in 2 conversations` (CSS uppercase) |
| 6 | Row | `Delete saved strategy` while other conversations use it | The row reads `Used in 2 conversations`; the delete button is disabled and its title reads `Used in 2 conversations; remove it from them before deleting it.`; the row stays |
| 7 | Cleanup | Delete the two consuming conversations (F7 step 4), then `Delete saved strategy` | A dialog `Delete "UAT saved S7"?` reads `This also deletes the strategy on PlasmoDB, and Strategist cannot restore it.`; `Delete` gives toast `Saved strategy deleted` and the row leaves the list |

## S8 - A strategy made on the site, opened in Strategist - plasmodb

| Step | Where | Do | Expect |
|---|---|---|---|
| 1 | plasmodb.org, signed in as account A | Build `Predicted Signal Peptide` for P. falciparum 3D7 (SignalP-6.0) and save it | The site shows 479 genes |
| 2 | Sidebar header | `Open a VEuPathDB strategy` (folder) | Dialog `Open a VEuPathDB strategy`, `Pick one of your PlasmoDB strategies, or paste a strategy's link or its numeric id. Strategist opens a conversation that holds it.`; the list shows the step-1 strategy with `479 results` |
| 3 | Dialog | Pick it, `Open` | Toast `Strategy opened`, `PlasmoDB strategy <id>`; a conversation holding the one step, 479 genes |
| 4 | Dialog | Paste a toxodb strategy link | `That link names a ToxoDB strategy. Open it on the ToxoDB website.`; `Open` stays disabled |
| 5 | Composer | Send `How many genes does this strategy return?` | 479 |

The app has no "import by signature" of a shared strategy link; this dialog is the import.

## S9 - Edit a parameter - core on plasmodb

| Step | Where | Do | Expect |
|---|---|---|---|
| 1 | The S4 conversation (363 genes) | Send `Change the transmembrane range to 1 to 99.` | Layout unchanged, `min_tm=1`: MINUS 191 genes (479, 1,628); the signal-peptide step keeps its WDK step id (`Summary` `Open results on PlasmoDB` link path ends with the same root step id as before) |
| 2 | Reply | Read | Says the signal-peptide criterion was kept. Measured: 191, 128 s, $0.081 |
| 3 | The site (`Open in <Site>`), the TM step, `Revise` | Change `Minimum Number of Transmembrane Domains` back to `2`, run it | The site's MINUS reads 363 |
| 4 | Composer | Send `How many genes does this strategy return now?` | 363: the answer reads the edit made on the site |

## S10 - Add a step - plasmodb

| Step | Where | Do | Expect |
|---|---|---|---|
| 1 | A fresh S2 conversation (116) | Send `Also keep only those predicted to be exported to the host cell, with an ExportPred score of at least 10.` | Layout `INTERSECT(INTERSECT(SP, TM), GenesByExportPrediction)` with `min_exportpred_score=10`: 5 steps, 25 genes (`GenesByExportPrediction` alone 191) |

Measured today: not added; six binds failed on `GenesByAntibodyArraypfal3D7_microarrayAntibody_Loffler_Natural_Infection` (a 500 on the site) and the reply said "the site could not load the ExportPred search definition" while that definition answered 200 (FND-3, blocker; 141 s, $0.114).

## S11 - Delete a step - plasmodb

| Step | Where | Do | Expect |
|---|---|---|---|
| 1 | The S4 conversation | Send `Remove the transmembrane-domain step.` | Card `Delete step 'Plasmodium falciparum 3D7 genes with 2 to 99 transmembrane domains' (GenesByTransmembraneDomains, 840 genes)?` naming the step it removes; `Approve` gives layout `GenesWithSignalPeptide`, 1 step, 479 genes. Measured: 479, $0.051 |

## S12 - Replace a subtree - plasmodb

| Step | Where | Do | Expect |
|---|---|---|---|
| 1 | A fresh S2 conversation | Send `Replace the transmembrane-domain search with the exported-protein prediction, ExportPred score at least 10.` | Layout `INTERSECT(GenesWithSignalPeptide, GenesByExportPrediction)`: 3 steps, 47 genes (479, 191). Measured: 47, 164 s, $0.090 |
| 2 | If an approval card appears | Read | `Replace step 'Transmembrane Domain Count' (GenesByTransmembraneDomains, 840 genes) and the steps under it?`, naming the step the edit replaces; `Deny` / `Approve`; `Approve` gives step 1's result |

## S13 - Clear - core on plasmodb

| Step | Where | Do | Expect |
|---|---|---|---|
| 1 | A conversation with a strategy, composer | Type `/clear`, Enter | The message `Clear the current strategy by calling clear_strategy with confirm=true.` is sent; an approval card `Clear the strategy? This removes every step from this conversation and from VEuPathDB.` with `Deny` / `Approve`; trace summary `Waiting for you` |
| 2 | Approval card | `Deny` | `Denied`; a reply says the strategy is unchanged and asks for approval to clear |
| 3 | Composer | `/clear` again, `Approve` | `Approved`; caption `Strategy cleared - user cleared the strategy`; reply "The current strategy has been cleared."; the Strategy panel shows `No strategy built yet`; the strategy is gone on the site. Measured: deny 12 s, approve 10 s, $0.004 each |

## S14 - A count question builds - plasmodb

| Step | Where | Do | Expect |
|---|---|---|---|
| 1 | New conversation | Send `How many protein-coding genes does 3D7 have?` | Layout `GenesByGeneType` (`geneType=protein coding`, pseudogenes excluded): 1 step, 5,318 genes; the reply says 5,318. Measured: 5,318, 102 s, $0.070 |

## S15 - A question about one gene does not build - plasmodb

| Step | Where | Do | Expect |
|---|---|---|---|
| 1 | New conversation | Send `What does PF3D7_0708400 do?` | No `Strategy updated`, no Strategy panel steps; a figure `Sources` with literature links; the reply names heat shock protein 90. Measured: 31 s, $0.015 |

## S16 - Change an operator on the site - plasmodb

| Step | Where | Do | Expect |
|---|---|---|---|
| 1 | A fresh S2 conversation, `Open in <Site>` | On the site, revise the combine to `Union` | The site reads 1,203 genes |
| 2 | Composer | Send `How many genes does this strategy return now?` | 1,203; the Strategy panel's combine reads `Union` |

## S17 - A count per value of a column - vectorbase

| Step | Where | Do | Expect |
|---|---|---|---|
| 1 | New conversation | Send `Which genome assembly for the Anopheles gambiae species complex has the most RNA-Seq data?` | Trace row `Count by column` and no build row; no `Strategy updated` and no step added. A numbered table `Datasets by Organism(s), where Category is RNASeq`, `<n> datasets, <m> values`, ten rows a page, most first. The reply names `Anopheles gambiae PEST` with its count from the table. On QA 2026-10-16: 40 of 379 RNA-Seq datasets |
| 2 | Composer | Send `Count them by organism without the RNA-Seq filter.` | A second table titled `Datasets by Organism(s)`, its total larger than the first |
