"""Classifies exceptions raised by AI tools and formats the directive the agent reads."""

from __future__ import annotations

from enum import StrEnum

import httpx
from pydantic import BaseModel, ConfigDict, TypeAdapter
from veupathdb.errors import VEuPathDBError, WDKError

_PERMANENT_PHRASES = (
    "not configured",
    "not available",
    "not enabled",
    "service is disabled",
)

# A WDK status at or above this value is transient.
_WDK_SERVER_ERROR_THRESHOLD = 500

# The character limit for one rendered argument value.
_MAX_ARG_VALUE_CHARS = 120

# The character limit for the whole rendered argument string.
_MAX_ARGS_TOTAL_CHARS = 300


class RetryDetail(BaseModel):
    model_config = ConfigDict(extra="ignore")

    loc: tuple[str | int, ...] = ()
    msg: str


RETRY_DETAILS = TypeAdapter(list[RetryDetail])


class ErrorCategory(StrEnum):
    """The classification of an exception, which decides how the agent recovers."""

    TRANSIENT = "TRANSIENT"
    SEMANTIC = "SEMANTIC"
    PERMANENT = "PERMANENT"
    UNKNOWN = "UNKNOWN"


def _classify_runtime_error(error: RuntimeError) -> ErrorCategory:
    """Classifies a runtime error as permanent or unknown."""
    message = str(error).lower()
    if any(phrase in message for phrase in _PERMANENT_PHRASES):
        return ErrorCategory.PERMANENT
    return ErrorCategory.UNKNOWN


def classify_error(error: Exception) -> ErrorCategory:
    """Classifies an exception. The checks run from the most specific type to the
    least specific one."""
    if isinstance(error, WDKError):
        is_server_error = error.status >= _WDK_SERVER_ERROR_THRESHOLD
        return ErrorCategory.TRANSIENT if is_server_error else ErrorCategory.SEMANTIC

    if isinstance(error, VEuPathDBError):
        return ErrorCategory.SEMANTIC

    if isinstance(error, (httpx.TransportError, OSError)):
        return ErrorCategory.TRANSIENT

    if isinstance(error, RuntimeError):
        return _classify_runtime_error(error)

    return ErrorCategory.UNKNOWN
