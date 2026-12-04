from __future__ import annotations

from strategist.ai.graph._lead_stops import strategy_change
from strategist.ai.graph.state import PipelineState
from strategist.tests.unit.ai.lead.conftest import pipeline_state


def _edited(*, checked: bool) -> PipelineState:
    state = pipeline_state(user_prompt="find the 24 h responders")
    state.turn_markers.edited = True
    state.turn_markers.strategy_checked = checked
    return state


def test_a_change_is_checked_only_by_a_check_of_this_turn() -> None:
    assert [
        strategy_change(pipeline_state(user_prompt="what is a kinase?")),
        strategy_change(_edited(checked=False)),
        strategy_change(_edited(checked=True)),
    ] == ["unchanged", "unchecked", "checked"]
