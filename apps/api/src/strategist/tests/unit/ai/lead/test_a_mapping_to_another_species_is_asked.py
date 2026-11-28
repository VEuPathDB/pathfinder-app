from __future__ import annotations

from collections.abc import Collection

import pytest
from assistant_core.graph.turn_state import UserQuestionAnswer
from veupathdb_mcp.catalog import ParameterInfo

from strategist.ai.graph.state import StrategyDomainState
from strategist.ai.lead import card_sheets
from strategist.ai.lead.card_sheets import card_sheets as sheets_for_the_card
from strategist.ai.lead.deltas import FrameResult
from strategist.ai.lead.frame_requirements import questions_for_the_card
from strategist.ai.lead.lead_consult import apply_option_bindings
from strategist.ai.lead.sub_agent_tools import LeadDeps
from strategist.domain.strategy.operational_spec import (
    OperationalSpec,
    StructureNode,
)
from strategist.services.strategies.sheet_params import SheetReads
from strategist.tests._support.orthology_mappings import (
    LIVER,
    PBANKA,
    PF3D7,
    PVP01,
    experiment,
    intersected,
    kinases,
    leaf,
    organism_requirement,
    reach,
    signal_peptides,
)
from strategist.tests.unit.ai.lead.conftest import lead_deps, pipeline_state

_SHEET = reach().sheet


def _deps(spec: OperationalSpec) -> LeadDeps:
    domain = StrategyDomainState(
        requirements=[organism_requirement(PF3D7)], operational_spec=spec
    )
    return lead_deps(pipeline_state(user_prompt="kinases", domain=domain))


def _liver() -> LeadDeps:
    return _deps(intersected(kinases(PF3D7), experiment(LIVER, PBANKA)))


def _answered(deps: LeadDeps, label_at: int, key: str) -> OperationalSpec:
    domain = deps.state.domain
    [question] = questions_for_the_card(deps, FrameResult(), [])
    domain.record_questions([question])
    apply_option_bindings(
        deps.state,
        [
            UserQuestionAnswer(
                question_id="q1",
                prompt=question.question,
                chosen_labels=[question.options[label_at].label],
            )
        ],
        sheets={key: _SHEET},
    )
    spec = domain.operational_spec
    assert spec is not None
    return spec


def test_a_mapping_to_another_species_is_on_the_card() -> None:
    [question] = questions_for_the_card(_liver(), FrameResult(), [])

    assert [o.label for o in question.options] == [
        f"Map its genes to their {PF3D7} orthologs",
        f"Leave out the {LIVER} search",
    ]


def test_the_picked_mapping_puts_the_transform_over_the_experiment() -> None:
    spec = _answered(_liver(), 0, "c_stage_orthologs")

    transform = spec.criteria[-1]
    assert spec.structure is not None
    assert spec.structure.root.inputs[1] == StructureNode(
        kind="transform", criterion_id="c_stage_orthologs", inputs=[leaf("c_stage")]
    )
    assert (transform.carried, transform.resolved_params["organism"].source) == (
        False,
        "card",
    )


def test_leaving_the_experiment_out_drops_it() -> None:
    spec = _answered(_liver(), 1, "c_stage_orthologs")

    assert [c.id for c in spec.criteria] == ["c_kinase"]
    assert spec.structure is not None
    assert spec.structure.root == leaf("c_kinase")


def test_two_organisms_map_the_side_the_researcher_picks() -> None:
    deps = _deps(
        intersected(signal_peptides("c_pf", PF3D7), signal_peptides("c_pv", PVP01))
    )

    spec = _answered(deps, 1, "c_pv_orthologs")

    assert spec.structure is not None
    assert spec.structure.root.inputs[1] == StructureNode(
        kind="transform", criterion_id="c_pv_orthologs", inputs=[leaf("c_pv")]
    )
    assert questions_for_the_card(deps, FrameResult(), []) == []


async def test_the_card_reads_the_transform_sheet_for_a_picked_mapping(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _reads(*, site_id: str, search_names: Collection[str]) -> SheetReads:
        del site_id
        return {name: list[ParameterInfo](_SHEET) for name in search_names}

    monkeypatch.setattr(card_sheets, "parameters_of_searches", _reads)
    deps = _liver()
    [question] = questions_for_the_card(deps, FrameResult(), [])
    deps.state.domain.record_questions([question])
    answer = UserQuestionAnswer(
        question_id="q1",
        prompt=question.question,
        chosen_labels=[question.options[0].label],
    )

    read, unread = await sheets_for_the_card(deps.state, [answer])

    assert (read, unread) == ({"c_stage_orthologs": _SHEET}, {})
