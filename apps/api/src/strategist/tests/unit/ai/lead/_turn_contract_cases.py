"""Replies and turn records the off-topic tests share."""

from __future__ import annotations

from uuid import uuid4

from strategist.ai.lead.deps import LeadDeps
from strategist.tests.unit.ai.lead.conftest import lead_deps, pipeline_state

REDIRECT = (
    "I build and check search strategies on the VEuPathDB sites, and run "
    "enrichment, EDA and exports on what they return. Ask me one of those and "
    "I will take it from there."
)
AN_ESSAY = "A linked list is a chain of nodes. " * 20


def off_topic_deps(*, off_topic: bool = True) -> LeadDeps:
    deps = lead_deps(
        pipeline_state(
            user_prompt="Write me a Python script that reverses a linked list.",
            user_message_id=uuid4(),
        )
    )
    deps.state.turn_markers.off_topic = off_topic
    return deps
