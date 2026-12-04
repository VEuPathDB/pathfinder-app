---
type: Decision
title: A strategy is edited in chat or on the site
description: Strategist has no hand editor. A strategy changes through chat, where the Lead and its sub-agents write through the one commit path, or on the VEuPathDB website, which the next turn reads as an outside change. The sidebar keeps its tree, Save as reusable, Remove orphans (the one route edit, a step delete), the count refresh and the site link; inserting a saved strategy and exporting an EDA analysis send a chat message, so the model places the step. A hand editor inside Strategist was rejected.
tags: [product, strategy, frontend, site-alignment]
generated: { by: claude-code/opus-5.5, at: 2026-11-29T00:00:00Z }
status: stable
---

> Amended by [the single agent is the only Build agent](the-single-agent-is-the-only-build-agent.md): the Lead, its sub-agents, the ledger and the requirements this page names are deleted, and a Build turn runs the single agent.

# What was decided

A strategy changes in two ways only:

1. **In chat.** The Lead and its sub-agents write through the one commit path
   ([one commit path writes a strategy](one-commit-path-writes-a-strategy.md)).
2. **On the VEuPathDB website.** The next turn reads the site's strategy and takes an edit
   made there as an outside change; it never writes over it
   ([the strategy answers to a spec](the-strategy-answers-to-a-spec.md)).

Strategist has no expanded strategy view, no step editor, no parameter widgets and no
add-step, duplicate, rename or edge controls. The routes that only the editor called are gone:

- `POST /api/v1/conversations/step-counts`;
- `GET /api/v1/conversations/{id}/strategy/steps/{stepId}/records`;
- `POST /api/v1/sites/{siteId}/searches/{recordType}/{searchName}/param-specs`,
  `.../refreshed-dependent-params` and `.../validate`;
- `GET /api/v1/sites/{siteId}/record-types` and `GET /api/v1/sites/{siteId}/searches`;
- `POST /api/v1/sites/{siteId}/datasets`;
- `POST /api/v1/conversations/{id}/insert-saved`;
- the `export-step` action of `PATCH /api/v1/conversations/{id}/eda`.

The catalog reads and the dataset save stay in the libraries, where FRAME and BUILD call them.

# What stays in the sidebar

- The strategy tree, read only.
- **Save as reusable**, `POST /conversations/{id}/save-substrategy`.
- **Remove orphans**, a step delete. `POST /conversations/{id}/operations` takes `deleteStep`
  and nothing else; any other operation kind is a 422
  ([a step delete is refused while a writer holds a tree](a-canvas-edit-is-refused-while-a-writer-holds-a-tree.md)).
- The count refresh, `POST /conversations/{id}/refresh-counts`.
- **Open in <site>**, the link to the strategy on the site.

# What goes through chat

**Inserting a saved strategy.** The Saved Strategies page, the sidebar and the empty panel
send one message that names the saved strategy, and the step it should join when the
researcher picked one. FRAME binds the saved strategy as a criterion input
([a saved strategy is a criterion input](a-saved-strategy-is-a-criterion-input.md)).

**Exporting an EDA analysis.** "Export as step" sends one message that asks for the volcano
cut, or the subset's genes, as a step. The Lead's `eda_step` tool places it.

Each message is plain words the researcher could have typed. The model decides where the step
goes, and the turn shows what it did.

# What was rejected

**A hand editor inside Strategist.** It is a second write path beside the commit path. It must
track WDK's parameter rules (dependent vocabularies, dataset parameters, validation) and the
website's own strategy editor, which already does all of it. Each rule it restated could drift
from the site, and an edit made there is not one the model can explain. The website is where a
researcher edits by hand
([Strategist shows what the AI did, and the site edits](strategist-shows-what-the-ai-did-and-the-site-edits.md)).

**Keeping the insert and export routes beside chat.** They wrote a step the model did not
choose, at a place the model did not pick, and the spec did not state it until the next turn
read it back as an outside change.

# What would prove this wrong

`apps/api/src/strategist/tests/unit/transport/test_the_strategy_editor_routes_are_gone.py`
requires each deleted route to be absent from the served route table and the kept ones present.
`apps/api/src/strategist/tests/unit/transport/test_the_operations_route_takes_a_step_delete.py`
requires a step delete to apply and every other operation kind to be a 422.
