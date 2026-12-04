from __future__ import annotations

from assistant_core.memory.tombstones import compute_content_hash

from strategist.ai.graph.state import PipelineState, StrategyDomainState
from strategist.ai.lead.case_memory import collect_case_candidates
from strategist.ai.lead.memory_candidates import collect_memory_candidates
from strategist.domain.eda_thread import EdaAnalysisFacts, EdaExport
from strategist.domain.strategy.build_outcome import BuiltCounts
from strategist.tests.unit.ai.lead.conftest import pipeline_state

_GOAL = "which genes go up under heat shock in P. berghei"
_EXPORTED = BuiltCounts(by_step={"step_1": 1543}, root_id="step_1")


def _facts() -> EdaAnalysisFacts:
    return EdaAnalysisFacts(
        site_id="plasmodb",
        dataset_id="DS_53f554ec6a",
        study_id="DS_53f554ec6a",
        analysis_id="t4fszEJ",
        study_display_name="Heat shock RNA-Seq (Su et al.)",
        display_name="febrile versus normal",
        num_filters=1,
        num_computations=1,
        filter_summaries=["Species is P. berghei"],
        entity_counts=[],
        can_export_rows=True,
    )


def _export() -> EdaExport:
    return EdaExport(
        search_name="GenesByEdaVizWithCompute",
        step_id="step_1",
        dataset_id="DS_53f554ec6a",
        analysis_id="t4fszEJ",
        is_compute_backed=True,
        effect_size_threshold=1.0,
        significance_threshold=0.05,
        effect_direction="upAndDown",
    )


def _state(export: EdaExport | None) -> PipelineState:
    state = pipeline_state(
        user_prompt="export the genes up in the heat-shocked samples",
        domain=StrategyDomainState(eda_analysis=_facts()),
    )
    state.domain.record_request_text(_GOAL)
    state.turn_markers.eda_export = export
    return state


def test_an_eda_export_leaves_the_case_of_its_cut() -> None:
    [(value, key)] = collect_case_candidates(
        _state(_export()), graph=None, counts=_EXPORTED
    )

    assert value.content == {
        "case": "eda-export",
        "goal": _GOAL,
        "site": "plasmodb",
        "study": "Heat shock RNA-Seq (Su et al.)",
        "dataset": "DS_53f554ec6a",
        "analysis": "febrile versus normal",
        "filters": ["Species is P. berghei"],
        "search_name": "GenesByEdaVizWithCompute",
        "is_compute_backed": True,
        "effect_size_threshold": 1.0,
        "significance_threshold": 0.05,
        "effect_direction": "upAndDown",
        "exported_count": 1543,
    }
    assert key == f"case:{compute_content_hash(value.content)}"
    assert value.summary == (
        f"{_GOAL} reached 1543 results from Heat shock RNA-Seq (Su et al.) "
        "at |effect| >= 1.0, p <= 0.05"
    )


def test_a_subset_export_states_no_cut() -> None:
    export = _export().model_copy(
        update={
            "is_compute_backed": False,
            "effect_size_threshold": None,
            "significance_threshold": None,
            "effect_direction": None,
            "search_name": "GenesByEdaSubset",
        }
    )

    [(value, _)] = collect_case_candidates(_state(export), graph=None, counts=_EXPORTED)

    assert value.summary == (
        f"{_GOAL} reached 1543 results from Heat shock RNA-Seq (Su et al.)"
    )


def test_an_export_the_site_never_counted_leaves_no_case() -> None:
    assert (
        collect_case_candidates(_state(_export()), graph=None, counts=BuiltCounts())
        == []
    )


def test_a_checked_turn_offers_the_export_case() -> None:
    state = _state(_export())
    state.turn_markers.strategy_checked = True

    candidates = collect_memory_candidates(state, graph=None, counts=_EXPORTED)

    assert [
        value.content["case"] for value, _ in candidates if value.kind == "case"
    ] == ["eda-export"]
