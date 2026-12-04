"""How an agent run that raised is read: the refusal, the spent retries, the provider."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass

from pydantic import ValidationError
from pydantic_ai.exceptions import (
    ModelAPIError,
    ToolRetryError,
    UnexpectedModelBehavior,
)
from pydantic_ai.messages import FunctionToolResultEvent

from strategist.ai.capabilities.error_classification import RETRY_DETAILS

# A status below this is the request's own fault and is not sent again.
_SERVER_ERROR = 500


@dataclass(frozen=True)
class ToolRefusal:
    """One tool call the run sent back to the model, and the words it sent."""

    tool_name: str
    text: str


def refusal_of(event: FunctionToolResultEvent) -> ToolRefusal | None:
    """The refusal one tool result carries, or nothing when it succeeded.

    A validator's refusal arrives as error details rather than a sentence, so
    the messages are joined; the library's own retry instruction and its JSON
    dump stay out of what a reply quotes.
    """
    part = event.part
    if part.outcome != "retried":
        return None
    return ToolRefusal(tool_name=part.tool_name, text=_said(part.content))


def _said(content: object) -> str:
    match content:
        case str() as said:
            return said
        case details:
            return "; ".join(
                ": ".join([*map(str, d.loc[-1:]), d.msg])
                for d in RETRY_DETAILS.validate_python(details)
            )


def answer_refusal(exc: UnexpectedModelBehavior) -> str:
    """What the last check of a spent answer said, or nothing."""
    match exc.__cause__:
        case ToolRetryError(tool_retry=retry):
            return _said(retry.content)
        case ValidationError() as invalid:
            return _said(invalid.errors())
        case _:
            return ""


_OUTPUT_RETRIES_SPENT = "Exceeded maximum output retries ("


def spent_its_output_retries(exc: UnexpectedModelBehavior) -> bool:
    return exc.message.startswith(_OUTPUT_RETRIES_SPENT)


_TOOL_RETRIES_SPENT = re.compile(
    r"^Tool '(?P<tool>.+)' exceeded max retries count of \d+"
)


def exhausted_its_retries(
    exc: UnexpectedModelBehavior, refusals: Mapping[str, ToolRefusal]
) -> ToolRefusal | None:
    """The refusal of the tool whose retries the library says ran out, or nothing.

    The library raises this class itself for a spent tool or output budget, a
    token limit or a provider fault, with no field that names which, so the
    raised message is the discriminator: it names the tool the budget held.
    """
    spent = _TOOL_RETRIES_SPENT.match(exc.message)
    if spent is None:
        return None
    tool = spent["tool"]
    return refusals.get(tool, ToolRefusal(tool_name=tool, text=""))


def a_provider_call_failed(error: Exception) -> bool:
    return isinstance(error, (ModelAPIError, UnexpectedModelBehavior))
