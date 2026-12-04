from __future__ import annotations

from collections.abc import Sequence

from assistant_core.graph.turn_state import ConsultOption, UserQuestionAnswer
from pydantic import ConfigDict, Field
from veupathdb.model import CamelModel

from strategist.ai.lead.card_question import CardQuestion
from strategist.domain.strategy.questions import OpenQuestion


def card_questions(questions: Sequence[OpenQuestion]) -> list[CardQuestion]:
    """The recorded questions as the card asks them, each option by its label."""
    return [
        CardQuestion(
            id=f"q{index}",
            prompt=question.question,
            options=[
                ConsultOption(
                    label=o.label,
                    description=o.description,
                    recommended=o.label == question.recommended_value,
                )
                for o in question.options
            ],
        )
        for index, question in enumerate(questions, 1)
    ]


def the_card_asked(
    written: Sequence[CardQuestion], recorded: Sequence[OpenQuestion]
) -> list[CardQuestion]:
    offered = [q for q in recorded if q.options]
    held = card_questions(offered)
    prompts = {q.prompt for q in held}
    ids = {q.id for q in held}
    own = [q for q in written if q.prompt not in prompts]
    return [
        *held,
        *(
            q if q.id not in ids else q.model_copy(update={"id": f"own-{n}"})
            for n, q in enumerate(own, 1)
        ),
    ]


def answered_on_the_card(
    answers: Sequence[UserQuestionAnswer], shown: Sequence[CardQuestion]
) -> list[UserQuestionAnswer]:
    prompts = {q.id: q.prompt for q in shown}
    return [
        a.model_copy(update={"prompt": prompts[a.question_id]})
        if a.question_id in prompts
        else a
        for a in answers
    ]


class _ConsultCall(CamelModel):
    model_config = ConfigDict(extra="allow")

    questions: list[CardQuestion] = Field(default_factory=list)


def completed_consult_input(
    written: object, recorded: Sequence[OpenQuestion]
) -> dict[str, object]:
    call = _ConsultCall.model_validate(written)
    asked = call.model_copy(
        update={"questions": the_card_asked(call.questions, recorded)}
    )
    return asked.model_dump(by_alias=True, mode="json")
