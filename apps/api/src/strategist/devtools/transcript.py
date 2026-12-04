"""The transcript's facts section: every field the facts part holds, as the
product shows it."""

from __future__ import annotations

from strategist.domain.record_facts import SourceFact
from strategist.domain.turn_facts import StepFact, TurnFacts


def _step_lines(step: StepFact, sources: list[SourceFact]) -> list[str]:
    return [
        *step.lines(),
        *(f"  {s.line()}" for s in sources if s.step_id == step.step_id),
    ]


def facts_lines(facts: TurnFacts) -> list[str]:
    """The facts part line by line, each value with who set it. A record read
    from a step the facts part does not hold is named as not shown."""
    step_ids = {step.step_id for step in facts.steps}
    step_sources = [s for s in facts.sources if s.step_id]
    rest = facts.model_copy(
        update={"steps": [], "sources": [s for s in facts.sources if not s.step_id]}
    ).lines()
    return [
        "Strategy",
        *(line for step in facts.steps for line in _step_lines(step, step_sources)),
        *rest,
        *(
            f"not shown, its step is not in the facts: {s.line()}"
            for s in step_sources
            if s.step_id not in step_ids
        ),
    ]
