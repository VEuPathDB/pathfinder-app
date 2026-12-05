from __future__ import annotations

from typing import Annotated, Final

from assistant_core.graph.tool_summary import count_noun, with_summary
from pydantic import Field, StringConstraints
from pydantic_ai import RunContext
from pydantic_ai.messages import ToolReturn

from strategist.ai.lead.deps import LeadDeps

SUGGEST_QUESTIONS_DESCRIPTION: Final = (
    "Offer the questions the researcher may ask next, as rows under your reply. "
    "Write each one as the researcher would ask it. A click sends it to Explore. "
    "A later call replaces the questions of this turn."
)

type Question = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)
]


async def suggest_questions(
    ctx: RunContext[LeadDeps],
    questions: Annotated[
        list[Question],
        Field(min_length=1, max_length=3, description="One to three short questions."),
    ],
) -> ToolReturn[str]:
    ctx.deps.state.turn_markers.questions_offered = list(questions)
    return with_summary(
        "Stored.",
        action="Offered questions",
        result=count_noun(len(questions), "question"),
        ctx=ctx,
    )
