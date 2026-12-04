---
type: Decision
title: A text cut from a stated phrase is chosen
description: Who set a free-text value is decided by the typed text requirement its criterion links to that parameter. A text unequal to a linked exact phrase is chosen; a loose phrase is met through FRAME's link; the quote is never counted as a reading.
tags: [parameters, provenance, correctness]
generated: { by: claude-code/opus-5.5, at: 2026-09-30T00:00:00Z }
status: superseded
---

> Superseded by [the single agent is the only Build agent](the-single-agent-is-the-only-build-agent.md): the pipeline this decision governed is deleted.

# A text cut from a stated phrase is chosen

## Rule

- A text value is stated by a text requirement the criterion links to its
  parameter (`Criterion.answers`, see
  [a criterion links the requirement it answers](a-criterion-links-the-requirement-it-answers.md))
  through the same comparison the requirement check makes
  (`link_grounding.ground_text`): for a phrase the reader typed as exact, the
  value with its quotes stripped equals the phrase with the case folded; for a
  loose phrase, FRAME's link stands. Any other text is `chosen`, never
  `stated`. Its readings are derived from the bound text alone
  ([an assumed value is recorded](an-assumed-value-is-recorded-not-narrated.md)):
  the phrase reading of an unquoted text, the words reading of a quoted one.
- A text no requirement links to its parameter is `chosen`, or `default` when
  it is unset.
- Whether the value is unset is read when it binds, on the published sheet
  ([an assumed value is recorded](an-assumed-value-is-recorded-not-narrated.md)).

## Rejected

- **The linked quotes compared word by word, and a message's quotes read.** A
  text was once cut when every linked quote wrote other words, and kept when a
  message wrote it between quotes. Both read the prose for what the reader had
  already typed as a phrase and whether it is exact.
- **The words of every requirement phrase, read for a cut.** The value a model
  wrote for each requirement was searched for the bound text after a word that
  is not filler. It read a model-written value, so a paraphrase decided who set
  the text; the linked quote is the researcher's own words.
- **The researcher's message in place of the requirement phrases.** An
  organism written before the text ("Plasmodium falciparum 3D7 kinase genes")
  would mark every text after it chosen; the requirements hold the organism apart.
- **The quote the text was cut from counted as a reading.** A requirement
  phrase is a sentence, not a search term: the cut of "whose product is variant
  surface glycoprotein" was sent as a text and counted 987 genes beside the
  bound phrase's 768, and the cut "phrase GPI anchored" was shown as the phrase
  reading of `"GPI anchored"` at the words count. No search runs either text.

## Anchors

- giardiadb GenesByText in G. muris: the context read answers `text_expression`
  with the bound text as its initial value (published: `*reductase`). The
  unquoted text counts 4,497 genes, the quoted phrase 0.
- piroplasmadb GenesByText in B. bovis T2Bo: "erythrocyte surface antigen" and
  "variant erythrocyte surface antigen" each count 153 genes unquoted; the
  quoted phrase counts 1.
- tritrypdb GenesByText: the quoted `"GPI anchored"` counts 1 gene and the
  unquoted `GPI anchored` 12.
