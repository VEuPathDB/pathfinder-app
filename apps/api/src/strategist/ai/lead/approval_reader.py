from __future__ import annotations

from typing import Final

from veupathdb_mcp.catalog import (
    DecisionRequest,
    DecisionResponse,
    DecisionsTransport,
    PredicateQuestion,
    decide,
)

from strategist.ai.graph.state import PipelineState
from strategist.ai.lead.message_reader import FLAG_PROBABILITY
from strategist.ai.scripted import scripted
from strategist.domain.exchanges import exchanges_text
from strategist.platform.errors import ProviderKeyError
from strategist.platform.model_keys import is_mock_deployment

APPROVAL_QUESTION: Final = "approves"
_PURPOSE: Final = "approval reading"
_CONVERSATION_CHARS: Final = 2500


def approval_request(words: str, *, conversation: str) -> DecisionRequest:
    return DecisionRequest(
        input=(
            "## The conversation so far\n"
            + (conversation[-_CONVERSATION_CHARS:] or "(first message)")
            + "\n\n## The researcher's latest message\n"
            + words
        ),
        questions=[
            PredicateQuestion(
                name=APPROVAL_QUESTION,
                instructions=(
                    "The latest message only says yes to what the assistant last "
                    "offered or asked to run, and asks for nothing more: no change "
                    "of its own, no new request and no question."
                ),
            )
        ],
    )


async def _ask_the_service(request: DecisionRequest) -> DecisionResponse | None:
    return await decide(request, purpose=_PURPOSE)


async def approves(state: PipelineState, words: str) -> bool:
    if not words:
        return False
    ask: DecisionsTransport = (
        scripted().approval(words) if is_mock_deployment() else _ask_the_service
    )
    request = approval_request(
        words, conversation=exchanges_text(state.domain.exchanges)
    )
    try:
        response = await ask(request)
    except ProviderKeyError:
        return False
    answer = None if response is None else response.predicate(APPROVAL_QUESTION)
    return answer is not None and answer.probability >= FLAG_PROBABILITY


__all__ = ["APPROVAL_QUESTION", "approval_request", "approves"]
