---
type: Decision
title: Tool definitions stay static within a site
description: Keep the single agent's tool list identical across turns and state transitions on a given site, enforcing runtime prerequisites inside tool handlers instead of mutating tools[] via prepare=.
tags: [agents, prompt-caching, tools, performance]
generated: { by: antigravity, at: 2026-12-25T00:00:00Z }
status: accepted
---

# Tool definitions stay static within a site

## Decision

Only site-static `prepare=` predicates stay on the single agent (`offered_where_genes_are_held`, `offered_on_study_site`, `offered_where_orthology_transform_exists`, `offered_where_the_taxonomy_is`). Every state-dependent predicate (`offered_where_strategy_exists`, `offered_where_separation_exists`, `offered_where_control_set_attached`, `offered_with_open_study`, `offered_with_comparison`) and `pinned_conditional_tools` are removed. Prerequisites are enforced inside tool handlers (or `args_validator` for durable tools) with actionable `ModelRetry` messages.

## Why

Provider prompt caching (Anthropic and OpenAI) keys on the exact prefix of system instructions and tool definitions. Adding or removing 15 tools (~25k chars of schemas) mid-turn when a strategy is built, a control set is attached, or a study opens invalidates the prefix cache on the very next model call inside the same turn.

## Alternatives rejected

- Keeping dynamic `prepare=` predicates to save ~6k tokens on Turn 1. Rejected because any multi-step turn that touches studies, controls, or strategy writes pays full uncached input token cost for the entire conversation prefix after each state transition.
- Registering OrthoMCL and gene tools unconditionally everywhere. Rejected because site capabilities never change within a conversation, so site-static filtering preserves cache hits while keeping impossible site tools absent.
