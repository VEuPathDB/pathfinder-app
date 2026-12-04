"""A case named after a long goal is cut at the last word that fits, and says so."""

from __future__ import annotations

from veupathdb.domain.strategy import StepKind, StrategyStep

from strategist.ai.lead.case_memory import collect_case_candidates
from strategist.domain.strategy.build_outcome import BuiltCounts
from strategist.domain.strategy.session import StrategyGraph
from strategist.tests.unit.ai.lead.conftest import pipeline_state

_LONG_GOAL = (
    "Find Plasmodium falciparum 3D7 genes with a signal peptide, at least two "
    "transmembrane domains and gametocyte-specific expression."
)


def _name_of(goal: str) -> str:
    graph = StrategyGraph("g1", "signal peptides", "plasmodb")
    graph.steps = {
        "s1": StrategyStep(
            id="s1", kind=StepKind.SEARCH, search_name="GenesWithSignalPeptide"
        )
    }
    graph.recompute_roots()
    state = pipeline_state(user_prompt=goal)
    value, _key = collect_case_candidates(
        state, graph=graph, counts=BuiltCounts(by_step={"s1": 9}, root_id="s1")
    )[0]
    return value.name


def test_a_long_goal_is_cut_at_a_word_boundary_with_an_ellipsis() -> None:
    assert len(_LONG_GOAL) == 130

    name = _name_of(_LONG_GOAL)

    assert name == (
        "Find Plasmodium falciparum 3D7 genes with a signal peptide, at least two "
        "transmembrane domains and..."
    )
    assert len(name) <= 120


def test_a_goal_that_fits_is_kept_whole() -> None:
    goal = "Find Plasmodium falciparum 3D7 genes with a signal peptide"

    assert _name_of(goal) == goal
