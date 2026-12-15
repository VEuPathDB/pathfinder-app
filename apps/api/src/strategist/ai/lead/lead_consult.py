"""The consult tool: the card a question becomes and what its answer records."""

from __future__ import annotations

from assistant_core.graph.tool_summary import count_noun, with_summary
from assistant_core.graph.turn_state import UserQuestionAnswer
from pydantic_ai import RunContext
from pydantic_ai.messages import ToolReturn

from strategist.ai.lead.card_question import CardQuestion
from strategist.ai.lead.card_reply import CardReply
from strategist.ai.lead.deps import LeadDeps
from strategist.ai.lead.recorded_cards import answered_on_the_card, the_card_asked


async def consult_user(
    ctx: RunContext[LeadDeps],
    questions: list[CardQuestion],
    *,
    reply: CardReply,
) -> ToolReturn[list[UserQuestionAnswer]]:
    """Ask the researcher structured clarifying questions and pause the turn until answered.

    A question a tool recorded is asked exactly as recorded: its prompt and
    its option labels. This pauses the turn; the answers come back to you.
    ``reply`` streams above the card as the turn's reply.
    """
    del reply
    state = ctx.deps.state
    shown = the_card_asked(questions, state.domain.open_questions)
    pending = state.pending_approval
    card = "" if pending is None else pending.tool_call_id
    answers = answered_on_the_card(state.user_question_answers.get(card, []), shown)
    state.domain.answer_the_recorded(answers)
    return with_summary(
        answers,
        action="Asked you",
        result=count_noun(len(questions), "question"),
        ctx=ctx,
    )
