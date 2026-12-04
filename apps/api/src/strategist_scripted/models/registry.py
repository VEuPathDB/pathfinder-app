"""Every arc a test message can name, by the name its token carries."""

from __future__ import annotations

from dataclasses import replace

from strategist.ai.lead.intent import IntentClassification
from strategist_scripted.models.arc import Arc
from strategist_scripted.models.arc_readings import QUESTION, read_as
from strategist_scripted.models.directive import ECHO
from strategist_scripted.models.explore_arc import (
    EXPLORE_ARC,
    ONE_READING_ARC,
    explore_readings,
    no_reading,
    off_topic_reply,
    one_reading,
)
from strategist_scripted.models.single_arcs import (
    SINGLE_BUILD_ARC,
    SINGLE_REPLACE_ARC,
    SINGLE_ROW_ARC,
    single_build,
    single_replace,
    single_row,
)

_ASKED = Arc(reading=QUESTION)

ARCS: dict[str, Arc] = {
    ECHO: _ASKED,
    "off-topic": Arc(
        reading=read_as(IntentClassification.OFF_TOPIC), explore=off_topic_reply
    ),
    EXPLORE_ARC: replace(_ASKED, explore=explore_readings),
    "explore-no-reading": replace(_ASKED, explore=no_reading),
    ONE_READING_ARC: replace(_ASKED, explore=one_reading),
    SINGLE_BUILD_ARC: replace(_ASKED, single=single_build),
    SINGLE_ROW_ARC: replace(_ASKED, single=single_row),
    SINGLE_REPLACE_ARC: replace(_ASKED, single=single_replace),
}


class UnknownArcError(LookupError):
    """A message names an arc the registry does not hold."""


def arc_named(name: str) -> Arc:
    if name not in ARCS:
        msg = f"No mock arc is named {name!r}. Known arcs: {sorted(ARCS)}"
        raise UnknownArcError(msg)
    return ARCS[name]
