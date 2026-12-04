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
_PURPOSE: Final = "message reading"

type Decide = Callable[[DecisionRequest], Awaitable[DecisionResponse | None]]


async def decide_reading(request: DecisionRequest) -> DecisionResponse | None:
    return await decide(request, purpose=_PURPOSE)


class ReaderInput(CamelModel):
    model_config = ConfigDict(frozen=True)

    conversation: str
    strategy: str
    steps: list[str] = Field(default_factory=list)
    message: str
    files: list[str] = Field(default_factory=list)


def _input(read: ReaderInput) -> str:
    steps = "\n".join(read.steps) or "(no steps)"
    attached = (
        f"\n\n## The files attached to it\n{', '.join(read.files)}"
        if read.files
        else ""
    )
    conversation = (
        read.conversation or "(this is the first message of the conversation)"
    )
    intro, _ = load_reading_guide()
    return (
        f"{intro}\n\n"
        f"## The strategy now\n{read.strategy}\n\n## Its steps\n{steps}\n\n"
        f"## The conversation so far\n{conversation}\n\n"
        f"## The researcher's latest message (label this one)\n{read.message}{attached}"
    )


async def reads_off_topic(read: ReaderInput, *, ask: Decide = decide_reading) -> bool:
    response = await ask(
        DecisionRequest(
            input=_input(read),
            questions=[
                PredicateQuestion(name=OFF_TOPIC, instructions=load_reading_guide()[1])
            ],
        )
    )
    answer = None if response is None else response.predicate(OFF_TOPIC)
    return answer is not None and answer.probability >= FLAG_PROBABILITY


__all__ = ["ReaderInput", "decide_reading", "reads_off_topic"]
