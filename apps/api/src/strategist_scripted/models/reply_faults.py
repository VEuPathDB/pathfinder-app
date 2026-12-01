"""The fault the turn contract answers: an open value asked in prose."""

from __future__ import annotations

from assistant_core.models.scripted import scripted_call
from pydantic import BaseModel, ConfigDict, Field
from pydantic_ai.messages import ToolCallPart

from strategist_scripted.models.arc import history_free
from strategist_scripted.models.fault_calls import (
    ANSWER,
    CONSULT,
    WrongCall,
)


class _Option(BaseModel):
    model_config = ConfigDict(extra="ignore")

    label: str
    recommended: bool = False


class _Question(BaseModel):
    model_config = ConfigDict(extra="ignore")

    prompt: str
    options: list[_Option] = Field(default_factory=list)

    def asked(self) -> str:
        chosen = [o.label for o in self.options if o.recommended]
        return f"{self.prompt} I recommend {chosen[0]}." if chosen else self.prompt


class _Card(BaseModel):
    model_config = ConfigDict(extra="ignore")

    questions: list[_Question]


def _open_value_in_prose(intended: ToolCallPart) -> ToolCallPart | None:
    """The arc's question card asked as a reply in prose instead."""
    if intended.tool_name != CONSULT:
        return None
    card = _Card.model_validate(intended.args_as_dict())
    return scripted_call(
        ANSWER,
        {
            "nextState": "await_user",
            "askedQuestions": [{"question": q.prompt} for q in card.questions],
            "prose": " ".join(q.asked() for q in card.questions),
        },
    )


open_value_in_prose: WrongCall = history_free(lambda: _open_value_in_prose)
