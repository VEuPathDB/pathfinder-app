"""A turn that built one step, as a budget stop reads it."""

from __future__ import annotations

from pydantic_ai.usage import RunUsage
from veupathdb.domain.strategy import StrategyStepNode, flatten_tree
from veupathdb.wdk import WDKStepTree

from strategist.domain.strategy.session import StrategyGraph, StrategySession
from strategist.domain.strategy.step_words import AddedSearch
from strategist.services.strategies.sync_state import WDKSyncState

SITE_ID = "vectorbase"
STEP = "step_83639bb9"
TITLE = "Up at 24 h against 18 h and 36 h"
SEARCH = "GenesByEdaSubset"
_WDK_STEP = 440_545_693
_WDK_STRATEGY = 330_683_723
STRATEGY_PAGE = (
    f"https://qa.vectorbase.org/vectorbase.qa/app/workspace/strategies/{_WDK_STRATEGY}"
)
URL = f"{STRATEGY_PAGE}/{_WDK_STEP}/summary:_default"
QUESTION = "Should the comparison use 18 h alone as the reference?"
BUDGET = (
    "I stopped this turn at its budget of 80 model calls. "
    "Narrow the request and send it again, and I will start a fresh turn on it."
)
BUILT_BUDGET = (
    "I stopped this turn at its budget of 80 model calls. The strategy above is "
    "built but not yet checked against your request. Say continue and I will "
    "check it and explain it."
)
CHECKED_BUDGET = (
    "I stopped this turn at its budget of 80 model calls. The strategy above is "
    "built and checked against your request. Say continue and I will go on from "
    "there."
)
WORDS = "genes higher at 24 h than at 18 h and 36 h"
ADDED = AddedSearch(step_id=STEP, search_display_name=TITLE, criterion_text=WORDS)
ADDED_LINE = f'This turn added 1 search step: "{TITLE}" ({WORDS}).'
NOT_CHECKED = "The strategy was not checked against your request this turn."
CHECKED = "The strategy was checked against your request."
CHANGED_NOTHING = "This turn changed nothing."
STRATEGY_LINE = (
    f'The strategy holds 1 step; the final step "{TITLE}" returns 70 genes. '
    f"It is on VEuPathDB at {URL}."
)


def hold_the_built_step(session: StrategySession, step: str = STEP) -> None:
    """Put one gene step that reached the site with 70 genes into the session."""
    graph = StrategyGraph(graph_id="g1", name="Aedes 72 h", site_id=SITE_ID)
    graph.record_type = "transcript"
    graph.steps = flatten_tree(
        StrategyStepNode(id=step, search_name=SEARCH, display_name=TITLE)
    )
    graph.recompute_roots()
    session.graph = graph
    session.sync_state = WDKSyncState(
        wdk_step_ids={step: _WDK_STEP},
        step_counts={step: 70},
        wdk_strategy_id=_WDK_STRATEGY,
        wdk_step_tree=WDKStepTree(step_id=_WDK_STEP),
    )


def built_session() -> StrategySession:
    """A strategy of one gene step that reached the site with 70 genes."""
    session = StrategySession(site_id=SITE_ID)
    hold_the_built_step(session)
    return session


AT_THE_CALLS = RunUsage(requests=80)
