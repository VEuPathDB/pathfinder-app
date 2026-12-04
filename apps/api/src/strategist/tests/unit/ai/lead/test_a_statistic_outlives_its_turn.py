"""A statistic the EDA service computed belongs to the thread: a later turn's
facts hold it, and a later read of one id replaces the earlier."""

from __future__ import annotations

from uuid import uuid4

from strategist.ai.lead.turn_facts import turn_facts
from strategist.domain.statistic_facts import StatisticFact, StatisticRowFact
from strategist.tests.unit.ai.lead.conftest import lead_deps, pipeline_state

_PCA = StatisticFact(
    id="stat_1c2d3e4f",
    kind="pca",
    title="PCA of 12 samples",
    rows=[
        StatisticRowFact(name="PC1", value="54.35%"),
        StatisticRowFact(name="PC2", value="12.79%"),
    ],
    statements=[
        "PC1 separates no pair of groups; every pair's ranges on PC1 overlap.",
    ],
)


def test_a_later_turn_holds_a_statistic_an_earlier_turn_computed() -> None:
    state = pipeline_state(user_prompt="Run a PCA colored by sex.")
    state.user_message_id = uuid4()
    state.domain.record_statistics([_PCA])
    state.user_message_id = uuid4()
    state.user_prompt = "Which component separates the sexes?"

    assert turn_facts(lead_deps(state)).statistics == [_PCA]


def test_a_later_read_of_one_statistic_replaces_the_earlier() -> None:
    state = pipeline_state(user_prompt="Run it again.")
    rerun = _PCA.model_copy(
        update={"rows": [StatisticRowFact(name="PC1", value="60%")]}
    )

    state.domain.record_statistics([_PCA])
    state.domain.record_statistics([rerun])

    assert state.domain.statistics == [rerun]
