---
type: Decision
title: A read says where an organism lives
description: An organism vocabulary read whose query matches no entry asks the tool server's `sites_holding_organisms` which component sites hold the organism, and its note names them and links a new conversation on each of them and on VEuPathDB, which holds the genes of every genomics site; the write refusal reads the same function, and both agents read a site map built from the sites config. Leaving the route on the write path alone, VEuPathDB as the only route, a note on every transform overview and a site list written in code or a prompt were rejected.
tags: [agents, catalog, cross-site, single-agent]
generated: { by: claude-code/opus-5.5, at: 2026-12-05T00:00:00Z }
status: stable
---

# What was decided

**One function names where an organism lives.** `services/strategies/organism_elsewhere.py::organism_home`
asks `veupathdb_mcp.catalog.sites_holding_organisms` for the component sites whose genome
list names the organism or one of its strains, drops the site the conversation is on and answers the sentence "<organism> is on <sites>." followed
by `services/site_routes.py::site_route_sentence`. On VEuPathDB itself it answers nothing,
because that site holds every genomics organism. A site that fails, or does not answer inside
`SITE_PRELOAD_TIMEOUT_SECONDS` (the budget of one site's catalog load), is named and leaves the
others' answer whole: beside the holders when another site holds the organism, and
as "Which site holds <organism> was not read" when no site that answered does.

**The profile search names what is found here.** Before that sentence, `organism_home` reads
this site's `GenesByOrthologPattern` tree (`veupathdb_mcp.catalog.PHYLETIC_PROFILE_SEARCH`) and
resolves each phrasing by its exact label (`PhyleticTree.resolve_terms`). A phrasing it names is
stated with its code: "<profile search> on <site> names <organism> (<code>), so <site> genes with
or without orthologs in it are found on <site>." The profile search covers every OrthoMCL genome on
every genomics site, so an organism another site holds is still a criterion here; only its own
genes are elsewhere. The single agent's instructions state the same fact, and that the ortholog
transform reaches only the organisms this site holds. The sentence is added only beside a route
or a site that was not read.

**Every phrasing is read in one call.** A read's query lists at most eight phrasings of one
organism (`get_parameter_options.query`, refused past eight at the call). `organism_home` passes
them all to `veupathdb_mcp.catalog.sites_holding_organisms`, which reads each site's genome list
once, inside the one site budget, and matches every phrasing against those lists, so the reads
are one per site however many phrasings arrive. Each phrasing gets its own line: the sites that
hold it, or the sites that did not answer. A phrasing that was not read never hides the next.

**The read that finds the organism missing carries it.** `get_parameter_options` on an
organism parameter (`ParameterInfo.organism_param`) whose query matched no entry appends the
sentence to the answer's `note`. A read whose site was not read says so in the note, and
so does a write refused for an organism no site that answered holds.
`read_experiment` gives the same route with its orthology sentence.

**The route links every site that holds the organism, then VEuPathDB.** `site_route_sentence`
links a new conversation (`new_conversation_url`, the site's Strategist page, as
[the site comes from the website](the-site-comes-from-the-website-that-frames-strategist.md))
on each site that holds the organism, then on VEuPathDB, "which holds the genes of every
genomics site". It says one strategy there holds both organisms only when the route is for
two: a search that takes this site's genes as its input step (a transform, read by
`organism_elsewhere.py::takes_this_sites_genes`) and names the organism, or another site's
experiment beside this site's genes (`read_experiment`). A read of a search that takes no
input step is for the organism alone.

**The sentence that writes the link vouches for it.** `site_route_sentence` records each page
it links into the turn's route links (`site_routes.py::route_links_into`), so the reply's link
renders after a read and after a refused write alike. No tool records the page itself. Every
node that runs an agent or applies a row is wrapped by `ai/graph/turn_node.py::turn_node`,
which rebuilds the state and opens the recorder on that turn's `TurnMarkers.route_links`, so
a clicked row's refused write records its link too. The checkpoint keeps the list, so a link
recorded before a card parks the turn is vouched for in the reply written after the resume.

**The write refusal reads the same function.** `refused_write_error` appends what the
transform reaches here and `organism_home`'s sentence to a refusal that names an organism
another site holds.

**The words come from config.** Every site name in the sentence, VEuPathDB's included, is
read from the sites config (`get_site(...).name`); no site list is written in code or in a
prompt. A study no genomics site publishes is labelled with VEuPathDB's site id.

**Both agents read a site map built from the same config.** `services/site_map.py::site_map_lines`
writes one line per site of the sites file the process loads: each genomics site's display name
and "genes", then VEuPathDB with "the genes of every site above", then OrthoMCL with its
`group` and `sequence` record classes only. The kind of each site is
`services/gene_sets/homes.py::site_kind`. `ai/agents/site_map.py::with_site_map` adds it as
"The sites" to the single and the Explore agents when each is built, so the instructions name no
site and say only that the genes of an organism this site does not hold are on another site the
map names.

**The reply carries the route.** A work line shows a tool's action and result, never its note,
so the reader section both agents share (`ai/agents/turn_reader.py`) says that a note naming
what the researcher can do next goes into the reply with its links. The single agent's line
names any tool, read or write, that meets the organism, and Explore links any url a tool of the
turn returned. No line names a site, an organism or a case.

**A route is never a row.** A row is a click that runs in this conversation, on this site, so
`suggest_next_steps` refuses a row whose label names another site of the sites config
(`domain/follow_ups.py::site_named` against `services/site_routes.py::other_site_names`). The
refusal (`row_route_refusal`) carries `site_route_sentence` for that site, which vouches for its
link, and asks for the route in the reply. A new row kind that opens a link was rejected: the reply
already carries vouched links, and a second place for the same route would drift from it.

# Why

The single agent reads before it writes. A turn that read the organism vocabulary, found no
entry and wrote nothing never met the write refusal, so the reply sent the researcher to a
component site that cannot hold both organisms in one strategy. VEuPathDB holds the genes of
every genomics site, VectorBase and HostDB included, and OrthoMCL holds only groups and
sequences, so VEuPathDB is the one route for a strategy across two sites' organisms. The
site that holds the organism is the shorter route for a strategy on that organism alone, so
the sentence offers both.

# Rejected

- **VEuPathDB as the only route.** A researcher who wants the organism alone is better
  served on the site that holds it, and "both organisms" is false for a read that named one.
- **The route on the write path alone.** The agent reads first and stops when the organism
  is missing, so the write that carried the route never ran.
- **A note on every transform overview.** It names no organism, adds the link to every
  orthology read, and the vocabulary read with the organism as its query already finds the
  absence.
- **A site list in code or in a prompt.** It drifts from the sites config the deployment
  serves.
