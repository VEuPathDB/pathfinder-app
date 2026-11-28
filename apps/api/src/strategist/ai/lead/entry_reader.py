from __future__ import annotations

import asyncio
from typing import Final

from veupathdb_mcp.catalog import (
    Choice,
    ChoiceQuestion,
    DecisionRequest,
    DecisionsTransport,
)

from strategist.ai.capabilities.decisions_spend import (
    answered_within,
    the_deployments_decisions,
)
from strategist.ai.lead.sub_agent_tools import LeadDeps
from strategist.ai.scripted import scripted
from strategist.domain.strategy.chosen_entries import (
    ENTRY_KEEPS,
    ChosenEntries,
    chosen_entries,
    keeps_the_entries,
)
from strategist.domain.strategy.operational_spec import OperationalSpec
from strategist.platform.model_keys import is_mock_deployment

ENTRY_QUESTION: Final = "entries"
ENTRY_PURPOSE: Final = "entry reading"
ENTRY_TIMEOUT_SECONDS: Final = 5.0

_READS: Final = {
    "one": "The phrase names exactly one of these entries.",
    ENTRY_KEEPS: (
        "The phrase names a class and these entries are all of it: a record "
        "with any one of them meets the phrase."
    ),
    "open": (
        "The phrase fits these entries but leaves open which of them, or how "
        "many, the researcher means."
    ),
}


def entry_request(chosen: ChosenEntries) -> DecisionRequest:
    listed = "\n".join(f"- {label}" for label in chosen.labels)
    return DecisionRequest(
        input=(
            f"## The researcher's phrase\n{chosen.phrase}\n\n"
            f"## The {chosen.display_name} entries a lookup of it found\n{listed}"
        ),
        questions=[
            ChoiceQuestion(
                name=ENTRY_QUESTION,
                instructions="What the researcher's phrase means of these entries.",
                choices=[Choice(value=v, description=d) for v, d in _READS.items()],
            )
        ],
    )


async def _kept(chosen: ChosenEntries, ask: DecisionsTransport | None) -> bool:
    if ask is None:
        return False
    response = await answered_within(entry_request(chosen), ask, ENTRY_TIMEOUT_SECONDS)
    answer = None if response is None else response.choice(ENTRY_QUESTION)
    return answer is not None and keeps_the_entries(answer.choice, answer.confidence)


async def _service(deps: LeadDeps) -> DecisionsTransport | None:
    if is_mock_deployment():
        return scripted().entries
    return await the_deployments_decisions(
        deps.runtime.db_session_factory, deps.state.user_id, purpose=ENTRY_PURPOSE
    )


async def judge_the_entries(spec: OperationalSpec, deps: LeadDeps) -> None:
    found = chosen_entries(spec, deps.state.domain.requirements)
    unjudged = list(
        {c.key: c for c in found if c.key not in deps.judged_entries}.values()
    )
    if not unjudged:
        return
    ask = await _service(deps)
    kept = await asyncio.gather(*(_kept(c, ask) for c in unjudged))
    deps.judged_entries.update(zip((c.key for c in unjudged), kept, strict=True))
