---
type: Decision
title: A parameter the site sets is never asked for
description: A hidden or read-only parameter is site-set, a rule the parameter type holds; the model is never shown one, the catalog refuses a value for one, and what the model sees of a dependency skips site-set parents. Letting the model set an in-vocabulary hidden value was rejected.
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
each required value it lacks, site-set or bindable, from its non-empty published
default, as the site's search form does (`fill_published_defaults`); WDK judges
the values with those defaults in them. A bindable default the model left out is
named in `substituted`. On qa.plasmodb.org a `GenesByTransmembraneDomains` step
with `max_tm` left out was refused `Cannot be empty.` and now runs at the
published `99`. The hazard is the site's own: a published default can be an
example, so `GenesByText` with no `text_expression` runs `*reductase`; the
overview the model reads shows every default before it leaves one out. An empty
published default (`[]` for an organism) is no default, so an organism left out
is still refused by name.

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
