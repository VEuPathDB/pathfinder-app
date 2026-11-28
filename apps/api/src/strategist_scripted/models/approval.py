from __future__ import annotations

from typing import Final

from veupathdb_mcp.catalog import (
    DecisionRequest,
    DecisionResponse,
    DecisionsTransport,
    PredicateAnswer,
)

from strategist.ai.lead.approval_reader import APPROVAL_QUESTION
from strategist_scripted.models.directive import directive_of

ASSENT_ARC: Final = "assent"


def approval_answer(*, approved: bool) -> DecisionsTransport:
    async def ask(request: DecisionRequest) -> DecisionResponse | None:
        del request
        return DecisionResponse(
            answers=[
                PredicateAnswer(
                    type="predicate",
                    name=APPROVAL_QUESTION,
                    probability=1.0 if approved else 0.0,
                )
            ]
        )

    return ask


def scripted_approval(words: str) -> DecisionsTransport:
    return approval_answer(approved=directive_of(words).arc == ASSENT_ARC)
