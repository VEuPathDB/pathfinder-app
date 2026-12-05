---
type: Decision
title: A parameter the site sets is never asked for
description: A hidden or read-only parameter is site-set, a rule the parameter type holds; the model is never shown one, the catalog refuses a value for one, a visible required value left out is refused naming its published default, and what the model sees of a dependency skips site-set parents. Letting the model set an in-vocabulary hidden value, and filling a visible default, were rejected.
tags: [parameters, frame, wdk]
generated: { by: claude-code/opus-5.5, at: 2026-11-21T00:00:00Z }
status: stable
---

# What was decided

Who sets a parameter is a fact of the parameter type. veupathdb-py
`WDKBaseParameter.site_set` is true for a parameter that is not visible or is
read-only, `bindable` is its negation, and `required` stands beside them. Every
reader asks the type: the sheet the model reads lists only bindable parameters
(`sheet_params_for_searches`), and a variant a comparison runs carries each
site-set value as the site holds it, never a value the model proposed. The
catalog refuses a site-set value with `SiteSetParameterError`, and a run fills
each site-set value it lacks from its default (`fill_site_set_defaults`). A
bindable required value the model left out is never filled: WDK creates and runs a
step under `FillStrategy.NO_FILL` (`AnswerSpecBuilder.build`), where an empty
required value is `Cannot be empty.` (`Param.handleEmptyValueCases`), and fills a
default only when it shows the form (`QuestionService.getDisplayableAnswerSpec`,
`FILL_PARAM_IF_MISSING`). A published default can be an example (`GenesByText`
publishes `text_expression` `*reductase` on QA), so sending one would run a search
nobody asked for. veupathdb-mcp `validate_parameters` refuses such a statement and
names each left-out value with the default its form starts at, so the model states
it: on qa.plasmodb.org, `GenesByTransmembraneDomains` with `max_tm` left out is
refused naming `99`.

A site-set value travels at the value a read under the bound parents gives. On
qa.plasmodb.org, `GenesByNgsSnps` under `organismSinglePick`
["Plasmodium vivax P01"] answers `eda_sample_table_suffix`
`sba1cd4a562_sample` (the published default is `s3be28bbe14_sample`), whether
the request leaves the suffix out or sends the stale one, and
`refreshed-dependent-params` answers the same value.

# Wire parents and stated parents

`ParamGraph` (veupathdb-py `domain/parameters/dependencies.py`) holds two
relations. Wire parents are every parent WDK declares, and only code that
mirrors WDK reads them: the dependent refresh, the deferral of a dependent
read, a measurement, and the checks that a parent moved. Stated parents are the
bindable ancestors reached through site-set parents, and everything the model
sees reads them. veupathdb-mcp `ParameterInfo` serves the stated relation and
keeps the wire relation unserved.

# Rejected

**Filling a visible required value from its published default.** It matches the form, not the
step: WDK creates a step with no fill, so a filled value is the host's guess, and an example
default (`*reductase`) runs a search nobody asked for without a word. A refusal that names the
default costs one retry and keeps the value the researcher's.

**Letting the model set a hidden value in its vocabulary.** A vocabulary check
does not make a hidden value safe. The website never draws a hidden parameter
and sends each one from its default or the saved step. Setting the hidden
RNA-Seq `channel` to its other entry made QA plasmodb answer 500, so a hidden
value in the vocabulary can still be a request the site cannot run.

**A list of site-fixed names in Strategist.** A local class that repeated the
rule let a reader that did not consult it ask for a hidden value. The rule is
on the type, so every reader gets the same answer.

# Anchor

`WDKBaseParameter.site_set` and `bindable` in veupathdb-py
`wdk/wdk_parameters.py`; `ParamGraph` in veupathdb-py
`domain/parameters/dependencies.py`; `ParameterInfo` in veupathdb-mcp
`catalog/param_formatting.py`; `SiteSetParameterError` in veupathdb-mcp
`catalog/site_set_params.py`; `parameters_of_searches` and
`sheet_params_for_searches` in `services/strategies/sheet_params.py`;
`_site_set` in `ai/tools/standalone/_variant_targets.py`.
