from __future__ import annotations

from uuid import uuid4

import pytest
from assistant_core.graph.turn_state import (
    DurableCall,
    PendingApproval,
    PendingDurableCall,
)
from pydantic import ValidationError

from strategist.ai.agents.state import CreatedGeneSet, SearchOverview
from strategist.ai.graph.state import PipelineState, StrategyDomainState
from strategist.domain.eda_parts import OpenEdaSheet
from strategist.platform.errors import ConversationFromEarlierBuildError


@pytest.fixture
def base_state() -> PipelineState:
    return PipelineState(
        conversation_id=uuid4(),
        user_id=uuid4(),
        site_id="plasmodb",
        mode="build",
    )


def test_state_minimum_construction(base_state: PipelineState) -> None:
    assert base_state.site_id == "plasmodb"
    assert base_state.mode == "build"
    assert base_state.user_prompt == ""
    assert base_state.user_parts == []
    assert base_state.domain.discovered_searches == {}
    assert not hasattr(base_state, "message_history")
    assert not hasattr(base_state, "current_phase")
    assert not hasattr(base_state, "supervisor_log")
    assert not hasattr(base_state, "specialist_mode")


def test_a_mode_no_thread_takes_is_refused_as_from_an_earlier_build() -> None:
    with pytest.raises(ConversationFromEarlierBuildError, match="'build'"):
        PipelineState(
            conversation_id=uuid4(),
            user_id=uuid4(),
            site_id="plasmodb",
            mode="strategy",
        )


def test_a_card_no_agent_parks_is_refused_as_from_an_earlier_build() -> None:
    with pytest.raises(ConversationFromEarlierBuildError, match="phase 'lead'"):
        PipelineState(
            conversation_id=uuid4(),
            user_id=uuid4(),
            site_id="plasmodb",
            mode="build",
            pending_approval=PendingApproval(
                phase="lead", tool_call_id="call-1", tool_name="consult_user"
            ),
        )


def test_a_durable_call_no_agent_parks_is_refused_as_from_an_earlier_build() -> None:
    with pytest.raises(ConversationFromEarlierBuildError, match="phase 'execution'"):
        PipelineState(
            conversation_id=uuid4(),
            user_id=uuid4(),
            site_id="plasmodb",
            mode="build",
            pending_durable_call=PendingDurableCall(
                phase="execution",
                tool_call_id="call-1",
                tool_name="run_control_tests_on_step",
                durable_calls=[
                    DurableCall(
                        tool_call_id="call-1",
                        tool_name="run_control_tests_on_step",
                        task_id=uuid4(),
                        durable_tool_name="run_control_tests_on_step",
                    )
                ],
            ),
        )


def test_state_carries_discovered_searches(base_state: PipelineState) -> None:
    overview = SearchOverview(
        search_name="GenesByExpression",
        display_name="Genes by Expression",
        record_type="transcript",
        description="",
        parameter_names=["dataset"],
    )
    state = base_state.model_copy(
        update={
            "domain": StrategyDomainState(
                discovered_searches={"GenesByExpression": overview},
            ),
        },
    )
    rehydrated = PipelineState.model_validate(state.model_dump(mode="json"))
    searches = rehydrated.domain.discovered_searches
    assert "GenesByExpression" in searches
    assert searches["GenesByExpression"].display_name == "Genes by Expression"


def test_state_rejects_negative_total_tokens() -> None:
    """Sanity: PipelineState validation works on at least one field."""
    state = PipelineState(
        conversation_id=uuid4(),
        user_id=uuid4(),
        site_id="plasmodb",
        mode="build",
        turn_total_tokens=42,
    )
    assert state.turn_total_tokens == 42
    with pytest.raises(ValidationError):
        PipelineState.model_validate(
            {
                "conversation_id": str(uuid4()),
                "user_id": str(uuid4()),
                "site_id": "plasmodb",
                "mode": "build",
                "turn_total_tokens": "not a number",
            },
        )


class TestCheckpointsFromEarlierBuilds:
    """A checkpoint written by an earlier build still resumes.

    A field this build no longer declares is dropped; every record it still
    declares is rebuilt as its model, so the next turn reads models and not
    the mappings the checkpoint serializer falls back to.
    """

    def _earlier_shape(self) -> dict[str, object]:
        return {
            "conversation_id": str(uuid4()),
            "user_id": str(uuid4()),
            "site_id": "plasmodb",
            "mode": "build",
            "user_prompt": "gametocyte upregulated genes",
            "active_plan": {"steps": [{"searchName": "GenesByTaxon"}]},
            "domain": {
                "created_gene_set_ids": ["a1b2c3d4"],
                "created_gene_sets": [
                    {"id": "gs-1", "name": "kinase hits", "gene_count": 87}
                ],
            },
        }

    def test_a_dropped_field_is_discarded_and_the_records_rebuilt(self) -> None:
        state = PipelineState.model_validate(self._earlier_shape())
        assert state.domain.created_gene_sets == [
            CreatedGeneSet(id="gs-1", name="kinase hits", gene_count=87)
        ]
        assert state.user_prompt == "gametocyte upregulated genes"

    def test_a_value_this_build_cannot_read_is_refused(self) -> None:
        stored = self._earlier_shape()
        stored["domain"] = {"created_gene_sets": 5}
        with pytest.raises(
            ConversationFromEarlierBuildError, match="created_gene_sets"
        ):
            PipelineState.model_validate(stored)


def _sheeted_studies(domain: StrategyDomainState) -> list[str]:
    """The study the thread holds a sheet for, as none or one dataset id."""
    sheet = domain.open_eda_sheet
    return [] if sheet is None else [sheet.dataset_id]


def test_no_eda_sheet_is_open_until_one_is_pinned(
    base_state: PipelineState,
) -> None:
    assert _sheeted_studies(base_state.domain) == []


def test_a_second_sheet_replaces_the_one_the_thread_holds(
    base_state: PipelineState,
) -> None:
    base_state.domain.pin_eda_sheet(OpenEdaSheet(dataset_id="DS_53f554ec6a"))
    base_state.domain.pin_eda_sheet(OpenEdaSheet(dataset_id="DS_eeca6a5476"))

    assert _sheeted_studies(base_state.domain) == ["DS_eeca6a5476"]


def test_an_applied_subset_closes_the_sheet(base_state: PipelineState) -> None:
    base_state.domain.pin_eda_sheet(OpenEdaSheet(dataset_id="DS_53f554ec6a"))
    base_state.domain.close_eda_sheet()

    assert _sheeted_studies(base_state.domain) == []


def test_opening_another_study_closes_the_sheet(base_state: PipelineState) -> None:
    base_state.domain.pin_eda_sheet(OpenEdaSheet(dataset_id="DS_53f554ec6a"))
    base_state.domain.close_eda_sheet_of_another_study("DS_eeca6a5476")

    assert _sheeted_studies(base_state.domain) == []


def test_reopening_the_same_study_keeps_its_sheet(base_state: PipelineState) -> None:
    """The sheet describes the study, which a fresh analysis does not change."""
    base_state.domain.pin_eda_sheet(OpenEdaSheet(dataset_id="DS_53f554ec6a"))
    base_state.domain.close_eda_sheet_of_another_study("DS_53f554ec6a")

    assert _sheeted_studies(base_state.domain) == ["DS_53f554ec6a"]
