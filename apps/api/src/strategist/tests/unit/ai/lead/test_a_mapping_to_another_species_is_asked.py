from __future__ import annotations

from collections.abc import Collection

import pytest
from assistant_core.graph.turn_state import PendingApproval, UserQuestionAnswer
from pydantic import TypeAdapter
from pydantic_ai.messages import ToolReturnPart
from veupathdb_mcp.catalog import ParameterInfo

from strategist.ai.agents.state import AgentToolState
from strategist.ai.graph.state import StrategyDomainState
from strategist.ai.lead import card_sheets
from strategist.ai.lead.card_sheets import card_sheets as sheets_for_the_card
from strategist.ai.lead.deltas import FrameResult
from strategist.ai.lead.frame_requirements import questions_for_the_card
from strategist.ai.lead.lead_consult import (
    CardAnswer,
    apply_option_bindings,
    consult_user,
)
from strategist.ai.lead.recorded_cards import card_questions
from strategist.ai.lead.sub_agent_tools import LeadDeps, apply_agent_state
from strategist.domain.strategy.operational_spec import (
    OperationalSpec,
    SpecStructure,
    StructureNode,
)
from strategist.domain.strategy.organism_remedy import OrthologyReach
from strategist.domain.strategy.organism_scope import SiteTaxa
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
from strategist.tests._support.run_context import run_context_for
from strategist.tests.unit.ai.lead.conftest import lead_deps, pipeline_state
from strategist.tests.unit.ai.tools.conftest import agent_run_context

_SHEET = reach().sheet


def _deps(spec: OperationalSpec) -> LeadDeps:
    domain = StrategyDomainState(
        requirements=[organism_requirement(PF3D7)],
        operational_spec=spec,
        orthology_reach=reach(),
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


def test_the_card_reads_the_reach_the_pass_held() -> None:
    deps = lead_deps(pipeline_state())
    state = AgentToolState()
    state.orthology_reach = reach()

    apply_agent_state(deps, agent_run_context(agent_state=state).deps)

    assert deps.state.domain.orthology_reach == reach()


def test_the_card_offers_no_mapping_the_pass_could_not_place() -> None:
    deps = _liver()
    deps.state.domain.orthology_reach = OrthologyReach(
        taxa=SiteTaxa(listed=frozenset()), sheet=_SHEET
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


async def test_a_mapping_whose_side_left_the_plan_is_refused_in_words(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _reads(*, site_id: str, search_names: Collection[str]) -> SheetReads:
        del site_id
        return {name: list[ParameterInfo](_SHEET) for name in search_names}

    monkeypatch.setattr(card_sheets, "parameters_of_searches", _reads)
    deps = _liver()
    [question] = questions_for_the_card(deps, FrameResult(), [])
    deps.state.domain.record_questions([question])
    kept = OperationalSpec(criteria=[kinases(PF3D7)])
    kept.structure = SpecStructure(root=leaf("c_kinase"))
    deps.state.domain.operational_spec = kept
    deps.state.pending_approval = PendingApproval(
        phase="lead", tool_call_id="call_card", tool_name="consult_user"
    )
    label = question.options[0].label
    deps.state.user_question_answers = {
        "call_card": [
            UserQuestionAnswer(
                question_id="q1", prompt=question.question, chosen_labels=[label]
            )
        ]
    }

    returned = await consult_user(
        run_context_for(deps, "call_card"),
        questions=card_questions([question]),
        reply="One mapping decides it.",
    )

    part = ToolReturnPart(
        tool_name="consult_user", content=returned.return_value, tool_call_id="c"
    )
    answers = TypeAdapter(list[CardAnswer]).validate_json(part.model_response_str())
    assert [why for a in answers for why in a.refused] == [
        (
            f"{label!r} binds nothing: the plan no longer holds c_stage, the side "
            "it maps. Frame the request again so the card asks about the plan as "
            "it stands"
        )
    ]
    assert deps.state.domain.operational_spec == kept
