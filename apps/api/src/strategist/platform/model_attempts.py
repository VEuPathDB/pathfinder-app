from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from pydantic_ai.capabilities import TRANSIENT_MODEL_ERRORS, RetryOnModelErrors
from pydantic_ai.capabilities.abstract import AbstractCapability
from pydantic_ai.exceptions import (
    ModelAPIError,
    ModelEmptyResponseError,
    ModelInvalidResponseError,
)
from pydantic_ai.messages import ModelResponse
from pydantic_ai.models import ModelRequestContext
from pydantic_ai.tools import RunContext

RETRIED_MODEL_ERRORS: tuple[type[ModelAPIError], ...] = (
    *TRANSIENT_MODEL_ERRORS,
    ModelEmptyResponseError,
    ModelInvalidResponseError,
)

_ATTEMPTS = 3

STREAM_ENDED_EARLY = "The model's response ended before it was complete."


def model_retries() -> RetryOnModelErrors[Any]:
    return RetryOnModelErrors(retry_on=RETRIED_MODEL_ERRORS, max_attempts=_ATTEMPTS)


@dataclass
class WholeResponsesOnly(AbstractCapability[Any]):
    async def after_model_request(
        self,
        ctx: RunContext[Any],
        *,
        request_context: ModelRequestContext,
        response: ModelResponse,
    ) -> ModelResponse:
        del ctx, request_context
        if response.state == "incomplete":
            raise ModelAPIError(response.model_name or "", STREAM_ENDED_EARLY)
        return response


__all__ = [
    "RETRIED_MODEL_ERRORS",
    "STREAM_ENDED_EARLY",
    "WholeResponsesOnly",
    "model_retries",
]
