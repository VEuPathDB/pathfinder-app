from __future__ import annotations

from collections.abc import Sequence
from typing import Annotated, Literal

from pydantic import ConfigDict, Discriminator, Field
from veupathdb.model import CamelModel

from strategist.domain.strategy.constraints import ConstraintKind
from strategist.domain.strategy.operational_spec import OperationalSpec
from strategist.domain.strategy.questions import OpenQuestion


class OrganismAsked(CamelModel):
    model_config = ConfigDict(frozen=True)

    kind: Literal["organism_asked"] = "organism_asked"
    quotes: list[str] = Field(min_length=1)
    questions: list[OpenQuestion] = Field(default_factory=list)

    @property
    def waits_on_the_researcher(self) -> bool:
        return True

    @property
    def asked(self) -> list[str]:
        return [q.question for q in self.questions]

    def render(self) -> str:
        named = ", ".join(f'"{quote}"' for quote in self.quotes)
        return f"the researcher naming the organism of {named}"


class CardWaits(CamelModel):
    model_config = ConfigDict(frozen=True)

    kind: Literal["card_waits"] = "card_waits"
    questions: list[OpenQuestion] = Field(min_length=1)

    @property
    def waits_on_the_researcher(self) -> bool:
        return True

    @property
    def asked(self) -> list[str]:
        return [q.question for q in self.questions]

    def render(self) -> str:
        return "the card's answer to: " + "; ".join(self.asked)


class SpecNotReady(CamelModel):
    model_config = ConfigDict(frozen=True)

    kind: Literal["spec_not_ready"] = "spec_not_ready"
    spec: OperationalSpec | None = None

    @property
    def waits_on_the_researcher(self) -> bool:
        spec = self.spec
        return spec is not None and bool(
            spec.open_slots or any(c.open_params for c in spec.criteria)
        )

    @property
    def asked(self) -> list[str]:
        return []

    def render(self) -> str:
        if self.waits_on_the_researcher:
            return "the researcher's values for the open slots"
        return "a plan whose every criterion is bound to a search"


BuildBlocker = Annotated[
    OrganismAsked | CardWaits | SpecNotReady, Discriminator("kind")
]


def questions_the_build_waits_on(
    spec: OperationalSpec | None, open_questions: Sequence[OpenQuestion]
) -> list[OpenQuestion]:
    if spec is None:
        return []
    return [q for q in open_questions if q.binds_into(spec)]


def build_blocker(
    spec: OperationalSpec | None,
    open_questions: Sequence[OpenQuestion],
    organisms_asked: Sequence[str],
) -> BuildBlocker | None:
    waiting = questions_the_build_waits_on(spec, open_questions)
    if organisms_asked:
        return OrganismAsked(
            quotes=list(organisms_asked),
            questions=[
                q
                for q in open_questions
                if q in waiting or q.dimension is ConstraintKind.ORGANISM
            ],
        )
    if waiting:
        return CardWaits(questions=waiting)
    if spec is None or not spec.ready_to_build:
        return SpecNotReady(spec=spec)
    return None


def waits_on_an_answer(blocker: BuildBlocker | None) -> bool:
    return blocker is not None and blocker.waits_on_the_researcher


def readiness_lines(blocker: BuildBlocker | None) -> list[str]:
    return [
        f"- ready_to_build: {blocker is None}",
        *([] if blocker is None else [f"- build waits on: {blocker.render()}"]),
    ]


__all__ = [
    "BuildBlocker",
    "CardWaits",
    "OrganismAsked",
    "SpecNotReady",
    "build_blocker",
    "questions_the_build_waits_on",
    "readiness_lines",
    "waits_on_an_answer",
]
