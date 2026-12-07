---
type: Backlog
title: A past call to an undeclared tool is checked on each provider
description: Every past call to a tool the current request does not offer is sent as text, on every provider, because no provider documents whether it accepts a history naming an undeclared tool; run one live check per provider once a working key is available, and send the call as a call where a provider accepts it.
tags: [models, history, caching]
generated: { by: claude-code/opus-5.5, at: 2026-12-07T00:00:00Z }
status: proposed
---

# A past call to an undeclared tool is checked on each provider

## What happens

A thread carries one model history for Explore and the single agent
([a thread carries its model history](../decisions/a-thread-carries-its-model-history.md)).
Before each request, `assistant_core.graph.thread_history.ForeignCallsAsText` renders every past
call to a tool the request does not offer, and its result, as text. Anthropic's and Google's
documentation say nothing on a history that names an undeclared tool, and pydantic-ai notes that
some providers refuse one. No working key was available to test it. The text form costs the
prompt cache of a turn that follows one by the other agent.

## Done when

One live request per provider (OpenAI, Anthropic, Google), each with a history holding a call
and a result of a tool the request does not declare, is recorded with its answer. Where a
provider accepts it, that provider's requests keep the call form, and a test pins the rule per
provider. Where it refuses, the text form stays and the recorded refusal is cited.
