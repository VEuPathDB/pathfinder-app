---
type: Decision
title: A failed model request is sent again before anything of it is shown
description: Every agent built through agent_capabilities carries the agent library's RetryOnModelErrors for an empty, unusable or transient response, three attempts in all, and fails a run whose stream ended before the provider's terminal event; a card call cut off before its input is a refused call in the trace, never a card; retrying only empty and invalid responses beside the SDK's own retries, and filtering superseded response origins in the reply gates, were rejected.
tags: [chat, streaming, lead, explore, sub-agents, provider]
generated: { by: claude-code/opus-5, at: 2026-12-02T00:00:00Z }
status: stable
---

# What was decided

- **Retry.** `platform/refusals.py::agent_capabilities` adds `platform/model_attempts.py::model_retries`,
  the agent library's `RetryOnModelErrors` on `RETRIED_MODEL_ERRORS`: the library's transient
  errors (rate limit, unavailable, server error, connection) plus `ModelEmptyResponseError` and
  `ModelInvalidResponseError`, three attempts on one model. A refused request (any other 4xx) and
  a refusal by the model are not sent again. The Lead, Explore, every sub-agent and the audit
  agents carry it, because each is built through that one function.
- **One retry owner.** `RetryOnModelErrors` sets the provider SDK's own retry count to zero for
  each attempt, so it names the transient errors the SDK retried before; a request is attempted
  three times, as the SDK's two retries did.
- **Nothing replaced is shown.** The library retries a streamed request only while its stream is
  opened, before its first event reaches the consumer, and the OpenAI Responses model raises an
  empty response at that point. A retried attempt therefore never streams text to the reply
  gates, and the attempt that answers is the only one they see.
- **A stream cut off early fails the run.** `WholeResponsesOnly` raises a `ModelAPIError` named
  `STREAM_ENDED_EARLY` when a response's state is `incomplete` (its stream ended before the
  provider's terminal event). The run ends as every provider failure does: the error chunk closes
  the open parts and withdraws the draft, the Lead and Explore answer with the fallback prose,
  and a sub-agent pass stops on `PhaseStopReason.PROVIDER`, which the system sends once more.
- **A cut-off call is a refused call.** `ai/graph/_lead_stops.py::run_stop_reply` answers an
  `OutputTokenLimitExceeded` (an `IncompleteToolCall` included) with `CUT_OFF` and the next step
  the strategy's state names. A card call cut off before its input arrived carries no
  `tool-input-available`, so the thread draws it as a refused call in the trace, as it draws
  any card whose arguments were refused, and never as a card.

# Why

An empty 200 from the provider ended the turn on an error the researcher could do nothing about,
and a stream that stopped early was taken as a whole answer. Each is a failure of the request,
not of the turn, and the library already knows which requests can be sent again without showing
anything twice.

# Rejected

- **Retry only empty and invalid responses, and keep the SDK's retries.** The capability zeroes
  the SDK's count on every attempt, so a rate limit or a 5xx would then fail on its first try.
- **Filter superseded origins in the reply gates.** Each model-stream event carries a
  `ModelResponseOrigin`, and a consumer of a durable engine or of a hook that streams a
  replacement response must drop the events of a superseded one. Neither runs here, and the gates
  read Vercel chunks, which carry no origin; carrying it to them would be code for a case this
  deployment cannot reach.
- **Send a cut-off stream again.** Its text has already reached the researcher, so the library
  refuses a retry after the response is streamed.
