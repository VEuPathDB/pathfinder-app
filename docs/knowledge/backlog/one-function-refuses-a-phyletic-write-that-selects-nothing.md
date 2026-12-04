---
type: Backlog
title: One function refuses a phyletic write that selects nothing
description: Three callers of phyletic_values_of turn its empty result into the no-selection refusal on their own; a library function that returns the three values or raises that refusal is the one home.
tags: [parameters, phyletic, veupathdb-mcp]
generated: { by: claude-code/opus-5.5, at: 2026-12-04T00:00:00Z }
status: proposed
---

# One function refuses a phyletic write that selects nothing

**What is known.** `veupathdb_mcp.catalog.phyletic_values_of` returns None when
the sheet is not phyletic or no list is stated, `{}` when the lists select no
species, and the three values otherwise. Three callers turn None or `{}` into
`PhyleticListError(PhyleticNoSelection())` each on its own:
`veupathdb_mcp/catalog/param_dag.py` (the read path),
`veupathdb_mcp/catalog/param_validation.py:_derived_phyletic_values` (the write
path, `{}` only) and `apps/api/src/strategist/services/experiment/variant_comparison.py:phyletic_values`.
The refusal is the same in all three.

**What changes.** Add one function in `veupathdb_mcp/catalog/param_phyletic.py`
that returns the three values or raises the no-selection refusal, call it from
`param_dag` and from `variant_comparison.phyletic_values`, release the library,
take the pin, and delete the two local mappings.
