from __future__ import annotations

from typing import Annotated, Final

from assistant_core.graph.tool_summary import count_noun, with_summary
from pydantic import Field
from pydantic_ai import RunContext
from pydantic_ai.messages import ToolReturn

from strategist.ai.lead.deps import LeadDeps
from strategist.domain.follow_ups import Question

SUGGEST_QUESTIONS_DESCRIPTION: Final = (
    "Offer the questions the researcher may ask next, as rows under your reply: "
    "what a researcher would ask next about what this turn found, such as why, how "
    "it compares or what the biology says. Write each one as the researcher would "
    "ask it. A click sends it to Explore. A later call replaces the questions of "
    "this turn."
)


async def suggest_questions(
    ctx: RunContext[LeadDeps],
    questions: Annotated[
        list[Question],
        Field(min_length=1, max_length=3, description="One to three short questions."),
    ],
) -> ToolReturn[str]:
    markers = ctx.deps.state.turn_markers
    markers.questions_offered = list(questions)
    markers.rows_offered = True
    return with_summary(
        "Stored.",
        action="Offered questions",
        result=count_noun(len(questions), "question"),
        ctx=ctx,
    )
