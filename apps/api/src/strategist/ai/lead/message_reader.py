from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Final

from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict, Field
from veupathdb_mcp.catalog import (
    DecisionRequest,
    DecisionResponse,
    PredicateQuestion,
    decide,
)

from strategist.ai.prompts.loader import load_reading_guide

FLAG_PROBABILITY: Final = 0.5
OFF_TOPIC: Final = "off_topic"
REMEMBER: Final = "remember"
_PURPOSE: Final = "message reading"

type Decide = Callable[[DecisionRequest], Awaitable[DecisionResponse | None]]


async def decide_reading(request: DecisionRequest) -> DecisionResponse | None:
    return await decide(request, purpose=_PURPOSE)


class AttachedFile(CamelModel):
    model_config = ConfigDict(frozen=True)

    name: str
    media_type: str

    @property
    def description(self) -> str:
        return (
            f"{self.name}, an {self.media_type} file the assistant reads in full; "
            "this reading sees only its name and kind"
        )


class ReaderInput(CamelModel):
    model_config = ConfigDict(frozen=True)

    conversation: str
    strategy: str
    steps: list[str] = Field(default_factory=list)
    message: str
    files: list[AttachedFile] = Field(default_factory=list)


def _input(read: ReaderInput) -> str:
    steps = "\n".join(read.steps) or "(no steps)"
    attached = (
        "\n\n## The files attached to it\n"
        + "\n".join(f"- {f.description}" for f in read.files)
        if read.files
        else ""
    )
    conversation = (
        read.conversation or "(this is the first message of the conversation)"
    )
    return (
        f"{load_reading_guide().intro}\n\n"
        f"## The strategy now\n{read.strategy}\n\n## Its steps\n{steps}\n\n"
        f"## The conversation so far\n{conversation}\n\n"
        f"## The researcher's latest message (label this one)\n{read.message}{attached}"
    )


def _flagged(response: DecisionResponse | None, name: str) -> bool:
    answer = None if response is None else response.predicate(name)
    return answer is not None and answer.probability >= FLAG_PROBABILITY


async def reads_off_topic(read: ReaderInput, *, ask: Decide = decide_reading) -> bool:
    guide = load_reading_guide()
    response = await ask(
        DecisionRequest(
            input=_input(read),
            questions=[
                PredicateQuestion(name=name, instructions=guide.questions[name])
                for name in (OFF_TOPIC, REMEMBER)
            ],
        )
    )
    return _flagged(response, OFF_TOPIC) and not _flagged(response, REMEMBER)


__all__ = ["AttachedFile", "ReaderInput", "decide_reading", "reads_off_topic"]
