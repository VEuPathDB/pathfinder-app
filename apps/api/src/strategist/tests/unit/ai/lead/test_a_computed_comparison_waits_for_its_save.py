"""A computed comparison's group ids outlive the turn while a card names its
handle, so the save the researcher approves later reads them with no rebuild."""

from __future__ import annotations

from typing import cast
from uuid import uuid4

import pytest
from assistant_core.graph.turn_state import PendingApproval, UserQuestionAnswer
from langgraph.runtime import Runtime
from pydantic_ai import ModelRetry

from strategist.ai.agents.state import AgentToolState
from strategist.ai.graph import nodes
from strategist.ai.graph.runtime import Context
from strategist.ai.graph.state import StrategyDomainState
from strategist.ai.lead.deltas import FrameResult
from strategist.ai.lead.dispatch_context import agent_deps_for
from strategist.ai.lead.frame_requirements import questions_for_the_card
from strategist.ai.lead.intent import IntentClassification, UserIntent
from strategist.ai.lead.lead_consult import apply_option_bindings
from strategist.ai.lead.recorded_cards import card_questions
from strategist.ai.lead.sub_agent_tools import LeadDeps, apply_agent_state
from strategist.ai.tools.standalone.frame_spec import set_criterion
from strategist.ai.tools.standalone.orthomcl_expressions import (
    ComputedComparison,
    build_phyletic_expression,
)
from strategist.domain.statistic_facts import statistic_id
from strategist.domain.strategy.save_offers import with_save_offers
from strategist.tests._support.group_list_site import served_group_list
from strategist.tests._support.orthomcl_clouds import genus_mean, served_genus_clouds
from strategist.tests._support.orthomcl_counts import SITE
from strategist.tests._support.run_context import run_context_for
from strategist.tests._support.tool_returns import returned
from strategist.tests.unit.ai.lead.conftest import (
    lead_deps,
    pipeline_state,
    user_intent,
)
from strategist.tests.unit.ai.tools.conftest import agent_run_context

_QUESTION = "groups with more proteins per genome in Toxoplasma than Plasmodium"


async def _framed(
    intent: UserIntent | None = None,
) -> tuple[LeadDeps, ComputedComparison]:
    deps = lead_deps(pipeline_state(SITE, user_message_id=uuid4()), intent=intent)
    state = AgentToolState()
    with served_genus_clouds():
        result = await build_phyletic_expression(
            agent_run_context(site_id=SITE, agent_state=state), genus_mean()
        )
    apply_agent_state(deps, agent_run_context(site_id=SITE, agent_state=state).deps)
    return deps, returned(result, ComputedComparison)


async def _finalized(deps: LeadDeps) -> StrategyDomainState:
    command = await nodes.finalize_turn_node(
        deps.state, cast("Runtime[Context]", Runtime(context=None))
    )
    update = command.update or {"domain": deps.state.domain}
    assert isinstance(update, dict)
    domain = update["domain"]
    assert isinstance(domain, StrategyDomainState)
    return domain


async def _saved(
    deps: LeadDeps,
    computed: ComputedComparison,
    monkeypatch: pytest.MonkeyPatch,
) -> list[list[str]]:
    agent = agent_deps_for(deps, call_id="call_save")
    with served_group_list(monkeypatch, counted=computed.groups) as site:
        await set_criterion(
            run_context_for(agent, "call_save"),
            criterion_id="c_more_in_toxo",
            text=_QUESTION,
            role="seed",
            computed_groups=computed.handle,
        )
    [criterion] = agent.agent_state.operational_spec_draft.criteria
    assert (criterion.search_name, criterion.result_count) == (
        "GroupsByNameList",
        computed.groups,
    )
    return site.uploaded


async def test_a_save_approved_in_the_next_turn_reads_the_held_ids(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    deps, computed = await _framed()
    [card] = with_save_offers([], deps.state.domain.computed_comparisons)
    deps.state.domain.record_questions([card])
    kept = await _finalized(deps)
    later = lead_deps(pipeline_state(SITE, domain=kept, user_message_id=uuid4()))
    apply_option_bindings(
        later.state,
        [
            UserQuestionAnswer(
                question_id="q1",
                prompt=card.question,
                chosen_labels=["Save them as a step"],
            )
        ],
        sheets={},
    )

    uploaded = await _saved(later, computed, monkeypatch)

    [shown] = card_questions([card])
    assert (shown.prompt, [o.label for o in shown.options]) == (
        "Save these 7,475 groups as a step?",
        ["Save them as a step", "Keep the counts only"],
    )
    assert "groups:" not in shown.model_dump_json()
    assert (sorted(kept.computed_comparisons), [len(ids) for ids in uploaded]) == (
        [computed.handle],
        [7475],
    )


async def test_the_card_of_a_framing_pass_offers_to_save_unsaved_groups() -> None:
    deps, _ = await _framed()

    asked = questions_for_the_card(deps, FrameResult(), [])

    assert [q.question for q in asked] == ["Save these 7,475 groups as a step?"]


async def test_a_save_is_refused_when_the_turn_asked_for_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    deps, computed = await _framed()
    agent = agent_deps_for(deps, call_id="call_save")

    with (
        served_group_list(monkeypatch, counted=computed.groups) as site,
        pytest.raises(ModelRetry) as refused,
    ):
        await set_criterion(
            run_context_for(agent, "call_save"),
            criterion_id="c_more_in_toxo",
            text=_QUESTION,
            role="seed",
            computed_groups=computed.handle,
        )

    assert str(refused.value).startswith(
        f"Saving {computed.handle} uploads its groups to the researcher's account"
    )
    assert (site.uploaded, agent.agent_state.operational_spec_draft.criteria) == (
        [],
        [],
    )


async def test_a_second_framing_pass_of_a_request_saves_the_first_ones_ids(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    deps, computed = await _framed(user_intent(IntentClassification.NEW_STRATEGY))

    uploaded = await _saved(deps, computed, monkeypatch)

    assert [len(ids) for ids in uploaded] == [7475]


async def test_a_comparison_no_card_names_is_dropped_at_the_turn_end() -> None:
    deps, computed = await _framed()
    deps.state.pending_approval = PendingApproval(
        phase="lead",
        tool_call_id="call_consult",
        tool_name="consult_user",
        tool_args={"question": "Which genus?"},
    )

    kept = await _finalized(deps)

    assert (kept.computed_comparisons, [s.id for s in kept.statistics]) == (
        {},
        [statistic_id("group_comparison", [computed.handle])],
    )
