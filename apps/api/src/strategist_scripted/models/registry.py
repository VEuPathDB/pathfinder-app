"""Every arc a test message can name, by the name its token carries."""

from __future__ import annotations

from dataclasses import replace

from strategist_scripted.models.arc import Arc
from strategist_scripted.models.directive import ECHO
from strategist_scripted.models.single_arcs import (
    ASK_ACCOUNT_ARC,
    EXPLORE_EXPORT_ARC,
    READ_LOOP_ARC,
    REMEMBER_ARC,
    SINGLE_BUILD_ARC,
    SINGLE_EXPORT_ARC,
    SINGLE_REPLACE_ARC,
    SINGLE_ROW_ARC,
    SINGLE_SIGNAL_ARC,
    explore_export,
    off_topic_reply,
    single_ask_account,
    single_build,
    single_export,
    single_read_loop,
    single_remember,
    single_replace,
    single_row,
    single_signal,
)

_ASKED = Arc()

ARCS: dict[str, Arc] = {
    ECHO: _ASKED,
    "off-topic": Arc(off_topic=True, single=off_topic_reply),
    "explore": _ASKED,
    "explore-no-reading": _ASKED,
    "explore-one-reading": _ASKED,
    "explore-onto": _ASKED,
    SINGLE_BUILD_ARC: replace(_ASKED, single=single_build),
    SINGLE_SIGNAL_ARC: replace(_ASKED, single=single_signal),
    SINGLE_ROW_ARC: replace(_ASKED, single=single_row),
    SINGLE_REPLACE_ARC: replace(_ASKED, single=single_replace),
    REMEMBER_ARC: replace(_ASKED, single=single_remember),
    ASK_ACCOUNT_ARC: replace(_ASKED, single=single_ask_account),
    READ_LOOP_ARC: replace(_ASKED, single=single_read_loop),
    SINGLE_EXPORT_ARC: replace(_ASKED, single=single_export),
    EXPLORE_EXPORT_ARC: replace(_ASKED, single=explore_export),
}


class UnknownArcError(LookupError):
    """A message names an arc the registry does not hold."""


def arc_named(name: str) -> Arc:
    if name not in ARCS:
        msg = f"No mock arc is named {name!r}. Known arcs: {sorted(ARCS)}"
        raise UnknownArcError(msg)
    return ARCS[name]
