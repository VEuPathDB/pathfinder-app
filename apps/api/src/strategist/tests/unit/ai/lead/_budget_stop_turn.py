"""A turn that built one step and saw verification object, as a budget stop reads it."""

from __future__ import annotations

from pydantic_ai.usage import RunUsage
from veupathdb.domain.strategy import StrategyStepNode, flatten_tree
from veupathdb.wdk import WDKStepTree

from strategist.ai.graph.state import PhaseDisposition, VerificationDigest
from strategist.ai.lead.ledger_sections import BuildSection
from strategist.domain.strategy.build_outcome import BuildOutcome, NodeResult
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
OBJECTION = "The step keeps genes higher at 24 h than at 36 h, not at 18 h."
QUESTION = "Should the comparison use 18 h alone as the reference?"
BUDGET = (
    "I stopped this turn at its budget of 80 model calls. "
    "Narrow the request and send it again, and I will start a fresh turn on it."
)
BUILT_BUDGET = (
    "I stopped this turn at its budget of 80 model calls. The strategy above is "
    "built but not yet checked. Say continue and I will check it and explain it."
)
CHECKED_BUDGET = (
    "I stopped this turn at its budget of 80 model calls. The strategy above is "
    "built and checked. Say continue and I will go on from there."
)
WORDS = "genes higher at 24 h than at 18 h and 36 h"
ADDED = AddedSearch(step_id=STEP, search_display_name=TITLE, criterion_text=WORDS)
ADDED_LINE = f'This turn added 1 search step: "{TITLE}" ({WORDS}).'
NOT_VERIFIED = "The strategy was not verified this turn."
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


def built_outcome(step: str = STEP) -> BuildOutcome:
    return BuildOutcome(
        pushed_step_ids=[step],
        wdk_strategy_id=_WDK_STRATEGY,
        node_results=[
            NodeResult(
                node_id=step,
                search_name=SEARCH,
                wdk_step_id=_WDK_STEP,
                status="ok",
            )
        ],
    )


def built() -> BuildSection:
    return BuildSection(outcome=built_outcome(), pushed_count=1)


def objection() -> VerificationDigest:
    return VerificationDigest(
        disposition=PhaseDisposition.DONE,
        prose="The export read the wrong reference group.",
        reason=OBJECTION,
        success=False,
    )


AT_THE_CALLS = RunUsage(requests=80)
