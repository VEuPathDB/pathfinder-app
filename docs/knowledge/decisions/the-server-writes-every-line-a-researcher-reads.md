---
type: Decision
title: The server writes every line a researcher reads
description: Our code's words for a turn are composed once, on the server, by the domain models that already state them to the model; the web draws those fields and composes no sentence; a sentence never splices the text of two authors; a web-side wording module and per-surface copies were rejected.
tags: [thread, facts, wording]
generated: { by: claude-code/opus-5.5, at: 2026-12-05T00:00:00Z }
status: stable
---

# What was decided

A line a researcher reads can hold text from five authors: the request, the model, our code,
WDK and the provider. Our code owns the grammar of every line it builds, and it builds each
line once, on the server:

- `TurnFacts` and its parts (`domain/turn_facts.py`) carry the text the summary draws as
  computed fields (`StepFact.count_text`, `StepFact.removal_lines`, `TurnFacts.result_text`,
  `TurnFacts.size_text`, `TurnFacts.caveats_text`, `TurnFacts.count_rows`, `SavedSetFact.text`),
  from the same methods that write `TurnFacts.lines()` for the model and the eval extract.
  `DataFacts.tsx`, `FactsReads.tsx` and `TurnSummary.tsx` draw them and compose no count,
  noun or clause. The summary's label names the result and the caveats, never a count of
  its own sections.
- A variant comparison carries `VariantResult.differs_lines` (each parameter by its display
  name), `PairwiseOverlap.text` (a Jaccard index to two decimals) and `VariantComparison.caption`;
  `DataVariantComparison.tsx` draws them.
- A work line's lookups say what each lookup read, from the tool's own words in
  `ai/agents/tool_reads.py` ("ran 3 search lookups", "read the details of 3 searches"), and
  `check_strategy` names what differs (`StrategyCheck.result`), not how many mismatches.
- A count's noun comes from the record type through `count_words.counted_noun`.
- A strategy's step count is the site's: its searches and transforms, never its combines
  (`StrategyGraph.site_step_count`, WDK's `leafAndTransformStepCount`). Every size line
  (`graph_helpers.count_summary`) and the change line read it.
- A step is named by `combine_naming.step_label`, never by a WDK operator code.
- A WDK label or value appears only as a value in a slot; model text only in its own slot (the
  reason, the label, the reply).

A stored facts, change or comparison part that does not parse as today's model draws nothing,
as a stored part of a retired kind draws nothing; no migration rewrites one and no parser reads
an earlier shape.

# Rejected

- **A wording module in the web.** The server already writes every one of these lines for
  the model, so a web copy is a second home that drifts from the first: the summary showed
  "INTERSECTSignal peptides" while the model read another line.
- **Fixing each surface's line where it is drawn.** Each fix left the sibling surface stating
  the same fact its own way.
