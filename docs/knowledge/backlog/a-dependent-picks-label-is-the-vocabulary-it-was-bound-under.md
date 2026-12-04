---
type: Backlog
title: A dependent pick's label is the vocabulary it was bound under
description: A dependent pick is labelled on the vocabulary its own parents answer; the site-default count still reads a dependent pick at the published default, unmeasured until a recording shows a published default its bound parents do not list.
tags: [parameters, vocabulary, wdk]
generated: { by: claude-code/opus-5.5, at: 2026-09-30T00:00:00Z }
status: proposed
---

# A dependent pick's label is the vocabulary it was bound under

**What is known.** A row, a step's settings, a variant count and a controls offer build
each `BoundValue` through `value_binding.bind_values` on the sheet
`sheet_params.search_sheet` reads, which takes each dependent vocabulary from a read under
the step's own parents when they are not the published values (`value_binding.parents_moved`).
`pick_readings.site_default`, read by a variant's targets, counts a dependent pick at the
published default, which the bound-parent vocabulary may not hold.

**What is measured.** plasmodb `GenesByInterproDomain`, `domain_typeahead`
(`stated_parents`: `organism`, `domain_database`), read live with
`domain_database = Pfam`: the published read (default organism Haemoproteus
tartakovskyi strain SISKIN1) holds 1,509 entries; the read under Plasmodium
falciparum 3D7 holds 2,102, of which 665 the published read lacks (PF00013,
PF00051, PF00084, ...) and 72 it holds that the 3D7 read lacks.

**Done.** A value is labelled on the sheet its step's own parents answer, so a Pfam
domain bound for 3D7 keeps "KH domain"
(`tests/fixtures/wdk/search_genes_by_interpro_domain_under_pf3d7_pfam.json`).

**What remains.**
- `pick_readings.site_default` counts a dependent pick at the published default.
  The `GenesByInterproDomain.domain_typeahead` default is `[]`, so it counts
  nothing there; a dependent pick whose published default is a term its bound
  parents do not list has not been found yet, and finding one is the first step.

**Done when.** A recorded dependent pick with a non-empty published default
shows whether the site-default count needs the bound-parent vocabulary.
