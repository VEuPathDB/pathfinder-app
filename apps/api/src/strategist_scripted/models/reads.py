"""What an arc reads back from the tool returns and the instructions of a run."""

from __future__ import annotations

from assistant_core.capabilities.stable_instructions import briefing_now
from assistant_core.models.scripted import (
    current_turn,
    refused_returns,
    tool_return_parts,
)
from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict, Field
from pydantic_ai.messages import ModelMessage, ModelRequest


class ToolAnswer(CamelModel):
    """The fields of one tool answer an arc reads; the rest are ignored."""

    model_config = ConfigDict(extra="ignore", from_attributes=True)


def _compacted(content: object) -> bool:
    """A compacted answer is text that holds no field."""
    match content:
        case str():
            return True
        case _:
            return False


def returns_of[T: ToolAnswer](
    messages: list[ModelMessage], tool: str, shape: type[T]
) -> list[T]:
    """Every answer ``tool`` gave in the run, in ``shape``. An answer of
    another shape fails."""
    return [
        shape.model_validate(part.content)
        for part in tool_return_parts(messages)
        if part.tool_name == tool and not _compacted(part.content)
    ]


def last_answer(messages: list[ModelMessage], tool: str) -> object | None:
    """The newest answer ``tool`` gave that is not compacted text."""
    answers = [
        part.content
        for part in tool_return_parts(messages)
        if part.tool_name == tool and not _compacted(part.content)
    ]
    return answers[-1] if answers else None


def last_return[T: ToolAnswer](
    messages: list[ModelMessage], tool: str, shape: type[T]
) -> T | None:
    found = returns_of(messages, tool, shape)
    return found[-1] if found else None


def refusal_of(messages: list[ModelMessage], tool: str) -> str | None:
    """The newest refusal ``tool`` sent back this turn, as the model reads it."""
    refused = [
        p for p in refused_returns(current_turn(messages)) if p.tool_name == tool
    ]
    return refused[-1].model_response_str(wrap_if_error=False) if refused else None


def pinned_on(message: ModelMessage) -> str | None:
    """The instructions a request pins, or None for a response."""
    match message:
        case ModelRequest(instructions=instructions):
            return instructions or ""
        case _:
            return None


def pinned_briefings(messages: list[ModelMessage]) -> list[str]:
    """The briefing each request of the run read: its instructions with every
    section update the run sent by then, oldest request first."""
    return [
        briefing_now(text, messages[: index + 1])
        for index, message in enumerate(messages)
        if (text := pinned_on(message)) is not None
    ]


def instructions_of(messages: list[ModelMessage]) -> str:
    """The briefing the newest request of the run read."""
    read = pinned_briefings(messages)
    return read[-1] if read else ""


class _Step(ToolAnswer):
    id: str
    wdk_step_id: int | None = None
    primary_input_step_id: str | None = None
    secondary_input_step_id: str | None = None


class _Strategy(ToolAnswer):
    steps: list[_Step] | None = None


def _root(messages: list[ModelMessage]) -> tuple[_Step | None, dict[str, _Step]]:
    read = last_return(messages, "get_strategy", _Strategy)
    steps = {s.id: s for s in (read.steps or [])} if read is not None else {}
    inputs = {s.primary_input_step_id for s in steps.values()} | {
        s.secondary_input_step_id for s in steps.values()
    }
    root = next((s for s in steps.values() if s.id not in inputs), None)
    return root, steps


class _Digest(ToolAnswer):
    success: bool = False
    prose: str = ""


class _Verified(ToolAnswer):
    digest: _Digest = Field(default_factory=_Digest)


def verified(messages: list[ModelMessage]) -> bool:
    """Whether the newest verification of the run reported success."""
    read = last_return(messages, "verify_strategy", _Verified)
    return read is not None and read.digest.success


class _Created(ToolAnswer):
    id: str


class _SavedSet(ToolAnswer):
    gene_set_created: _Created


class _Listed(ToolAnswer):
    gene_sets: list[_Created] = Field(default_factory=list)


def gene_set_id(messages: list[ModelMessage]) -> str | None:
    """The set this run saved, else the first set the listing names."""
    saved = last_return(messages, "save_gene_set", _SavedSet)
    if saved is not None:
        return saved.gene_set_created.id
    listed = last_return(messages, "list_gene_sets", _Listed)
    return listed.gene_sets[0].id if listed is not None and listed.gene_sets else None


class _ControlSet(ToolAnswer):
    control_set_id: str


def control_set_id(messages: list[ModelMessage]) -> str | None:
    built = last_return(messages, "build_control_set", _ControlSet)
    return None if built is None else built.control_set_id


class _PlanRead(ToolAnswer):
    rendered: str = ""


class GeneRecord(ToolAnswer):
    gene_id: str
    organism: str = ""
    product: str = ""
    record_url: str = ""


def gene_records(messages: list[ModelMessage]) -> list[GeneRecord]:
    return returns_of(messages, "read_gene_record", GeneRecord)


class _Note(ToolAnswer):
    id: str


def note_id(messages: list[ModelMessage]) -> str | None:
    read = last_return(messages, "note", _Note)
    return None if read is None else read.id
