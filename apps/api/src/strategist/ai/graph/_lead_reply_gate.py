"""The Lead's reply, streamed out of the arguments of the call it answers with.
The call stays in the trace without its prose; the model's own text is never
written."""

from __future__ import annotations

from dataclasses import dataclass, field

from pydantic import (
    JsonValue,
    TypeAdapter,
    ValidationError,
)
from pydantic_ai.ui.vercel_ai.response_types import (
    AbortChunk,
    BaseChunk,
    ErrorChunk,
    FinishStepChunk,
    MessageMetadataChunk,
    StartStepChunk,
    TextDeltaChunk,
    TextEndChunk,
    TextStartChunk,
    ToolInputAvailableChunk,
    ToolInputDeltaChunk,
    ToolInputErrorChunk,
    ToolInputStartChunk,
    ToolOutputAvailableChunk,
    ToolOutputDeniedChunk,
    ToolOutputErrorChunk,
)

from strategist.ai.graph._lead_capture import LeadRunCapture
from strategist.ai.graph._reply_stream import ReplyStream
from strategist.ai.lead.sub_agent_tools import LeadDeps
from strategist.ai.lead.turn_contract import LeadResponse, refuses_before_the_prose
from strategist.ai.lead.turn_record import owes_a_check

_ANSWER = TypeAdapter(LeadResponse)
_UNREADABLE = "Sent with arguments the answer does not accept."


def _unspoken(args: JsonValue) -> dict[str, JsonValue]:
    """An answer call's arguments as the trace shows them: every field but the
    prose, which only the reply shows; arguments that are no answer show none."""
    try:
        answer = LeadResponse.model_validate(args)
    except ValidationError:
        return {}
    return answer.model_dump(mode="json", by_alias=True, exclude={"prose"})


def _answer_so_far(args: str) -> LeadResponse | None:
    """The answer its arguments hold so far, once its prose has begun."""
    try:
        return _ANSWER.validate_json(
            args, experimental_allow_partial="trailing-strings"
        )
    except ValidationError:
        return None


@dataclass
class _Answer:
    args: str = ""
    streams: bool | None = None
    answered: bool = False


@dataclass
class LeadReplyGate:
    reply: ReplyStream
    deps: LeadDeps
    capture: LeadRunCapture
    answer_tool: str
    _answers: dict[str, _Answer] = field(default_factory=dict)

    def admit(self, chunk: BaseChunk) -> list[BaseChunk]:
        match chunk:
            case TextStartChunk() | TextDeltaChunk() | TextEndChunk():
                return []
            case ToolInputStartChunk(tool_name=name, tool_call_id=call_id) if (
                name == self.answer_tool
            ):
                self._answers[call_id] = _Answer()
                return [chunk]
            case MessageMetadataChunk():
                return [*self._settle(), chunk]
            case StartStepChunk() | FinishStepChunk() | ErrorChunk() | AbortChunk():
                return [*self.reply.settle(None), chunk]
            case _:
                return self._of_an_answer(chunk)

    def _of_an_answer(self, chunk: BaseChunk) -> list[BaseChunk]:
        match chunk:
            case ToolInputDeltaChunk(tool_call_id=call_id, input_text_delta=delta) if (
                call_id in self._answers
            ):
                return self._grow(self._answers[call_id], delta)
            case ToolOutputAvailableChunk(tool_call_id=call_id) if (
                call_id in self._answers
            ):
                self._answers[call_id].answered = True
                return [chunk]
            case ToolInputAvailableChunk(tool_call_id=call_id, input=args) if (
                call_id in self._answers
            ):
                return [chunk.model_copy(update={"input": _unspoken(args)})]
            case ToolInputErrorChunk(tool_call_id=call_id, input=args) if (
                call_id in self._answers
            ):
                unspoken = {"input": _unspoken(args), "error_text": _UNREADABLE}
                return [*self.reply.settle(None), chunk.model_copy(update=unspoken)]
            case (
                ToolOutputErrorChunk(tool_call_id=call_id)
                | ToolOutputDeniedChunk(tool_call_id=call_id)
            ) if call_id in self._answers:
                return [*self.reply.settle(None), chunk]
            case _:
                return [chunk]

    def _grow(self, answer: _Answer, delta: str) -> list[BaseChunk]:
        answer.args += delta
        so_far = _answer_so_far(answer.args)
        if so_far is None:
            return []
        if answer.streams is None:
            answer.streams = not (
                owes_a_check(self.deps) or refuses_before_the_prose(self.deps, so_far)
            )
        written = self.reply.written
        if not answer.streams or not so_far.prose.startswith(written):
            return []
        return self.reply.grow(so_far.prose[len(written) :])

    def _settle(self) -> list[BaseChunk]:
        """Close the streamed reply as the turn's when the run accepted the call
        it streamed from and owes no check that discards it."""
        response = self.capture.response
        last = next(reversed(self._answers.values()), None)
        answered = last is not None and last.answered
        if response is None or not answered or owes_a_check(self.deps):
            return self.reply.settle(None)
        settled = self.reply.settle(response.prose)
        if self.reply.shown == response.prose:
            self.capture.shown_reply = response
        return settled


__all__ = ["LeadReplyGate"]
