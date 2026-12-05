---
type: Backlog
title: EDA is rebuilt around what the researcher asks
description: A curated study's differential expression cut lands on the generic EDA search the site cannot revise, the export tool fails more often than it succeeds, the model is asked for arguments code already knows, the DE and PCA paths are barely exercised, and researchers cannot find EDA until the agent opens a study.
tags: [eda, tools, wdk-alignment, ux, cost]
generated: { by: claude-code/opus-5, at: 2026-12-05T00:00:00Z }
status: proposed
---

# EDA is rebuilt around what the researcher asks

## What happens

Every count below is from recorded eval and replay runs, not from researcher traffic.

1. **A curated DE cut cannot be revised on the site.** `services/eda/steps.py` writes every
   differential expression cut on the generic `GenesByEdaVizWithCompute`. The site shows that
   step as "Gene Dataset Filtering", with no groups and no cut to edit. The site also stamps one
   per-study search, `GenesByRNASeq{dataset}DESeq`, that opens in its own EDA notebook: 52 on
   PlasmoDB QA, 34 on ToxoDB, 225 on FungiDB, 171 on VectorBase. The decision for user datasets
   already rejects the generic export for this reason; curated studies are not covered.
2. **`create_eda_step` fails in 40 of 68 calls.** One tool holds two modes, chosen by whether the
   optional `volcano` argument is set; 25 failures were subset exports right after a DE run. The
   rule that a volcano export works only once the compute has finished is stated nowhere.
3. **The model supplies what code knows.** `run_eda_compute` asks for a fixed gene column, a value
   column from five reserved ids, and a method that follows from the value column (all 242 calls
   passed DESeq). `set_eda_filters` is two tools under one name, 6.5k characters; 23% of its 406
   calls set a filter. A DE turn makes about nine EDA calls before the compute.
4. **The DE and PCA paths are barely exercised.** 214 of 242 DE runs and 32 of 43 PCA runs never
   started, because the devtools harness runs no worker.
5. **Researchers cannot find EDA.** The Study rail icon and the EDA tab stay hidden until the agent
   has opened a study, no row can offer an EDA action, Explore uses only a study the conversation
   already holds, and the only way in is seven PCA starter prompts.
6. **Dead and costly surface.** `read_eda_statistics` was never called in 7,535 turns, and its
   two-by-two option answers 400 on PlasmoDB. The ten EDA tools are 24,447 characters, about 25%
   of the Build agent's tool text and 52% of Explore's, sent on every call. The catalog's EDA
   guidance (`veupathdb-mcp`) names no tool and drops the study's dataset id.

## What to do

First, changes that ship one at a time: a curated DE cut is written on the study's own DE search;
`read_eda_statistics` is deleted; the export splits into a subset tool and a volcano tool, each
offered only when it can work; the filter sheet folds into an existing call; the Study icon always
shows; the catalog guidance names the tool and keeps the dataset id.

Then the tools are rebuilt around the researcher's question, for example one `compare_samples` that
derives its columns and method in code (the DE path goes from nine calls to three), an EDA row kind,
and a worker in the eval harness. Handing DE wholly to the site's notebook was considered and
rejected: it moves the core analysis out of the conversation, and PCA has no site search.

## Open questions

- Does a curated DE cut move to the study's own search, given that saved strategies keep the
  generic one?
- Does Strategist keep writing an analysis document to the researcher's workspace for every study
  it opens?
- May Explore open a new study?
- Is there a planned use for `read_eda_statistics`?
- Is there researcher usage data to rank these by?
- Does a starter prompt advertise DE as well as PCA?

The measurements and scripts are in the survey this item was drawn from.
