"""The check that holds a reply to the turn it answers, and the correction it sends."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Final, Literal

from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict
from pydantic_ai import RunContext

from strategist.ai.lead.deps import LeadDeps
from strategist.domain.refusal import Check, Problem, Problems, RefusalKey
from strategist.platform.refusals import TURN_REFUSALS_PER_RULE, last_answer

OFF_TOPIC_REPLY_MAX_CHARS: Final = 400

CONTRACT_HEADING: Final = (
    "Your draft reply was withheld and not shown to the researcher because it "
    "does not match what the turn did. Write your complete reply again:"
)

MismatchKind = Literal["off_topic_essay", "unmet_request"]


class Mismatch(CamelModel):
    model_config = ConfigDict(frozen=True)

    kind: MismatchKind
    sentence: str


def off_topic_essay(prose: str, *, off_topic: bool) -> str | None:
    if not off_topic or len(prose) <= OFF_TOPIC_REPLY_MAX_CHARS:
        return None
    return (
        f"This turn asks for something Strategist does not do, and your reply "
        f"answers it. Write the redirect your instructions give instead: two "
        f"sentences, under {OFF_TOPIC_REPLY_MAX_CHARS} characters, naming what "
        f"Strategist does and inviting the user to rephrase. No code block, no "
        f"draft, no answer to what was asked."
    )


def _problems(mismatches: Sequence[Mismatch]) -> Problems:
    return Problems(
        found=tuple(
            Problem(key=RefusalKey(check=Check(m.kind)), sentence=m.sentence)
            for m in mismatches
        )
    )


def correct_once(
    ctx: RunContext[LeadDeps], mismatches: Sequence[Mismatch]
) -> list[Mismatch]:
    markers = ctx.deps.state.turn_markers
    charge = markers.answer_ledger.charge(_problems(mismatches), TURN_REFUSALS_PER_RULE)
    refused = set(charge.refused.keys())
    if refused and not last_answer(ctx):
        markers.answer_ledger = charge.ledger
        return [m for m in mismatches if RefusalKey(check=Check(m.kind)) in refused]
    if mismatches:
        markers.unchecked_reply = True
    return []


def correction_for(mismatches: Sequence[Mismatch]) -> str:
    return "\n\n".join([CONTRACT_HEADING, *(m.sentence for m in mismatches)])
