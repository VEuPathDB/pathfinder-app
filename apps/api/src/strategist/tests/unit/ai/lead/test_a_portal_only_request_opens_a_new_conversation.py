"""A request only the portal answers is sent to a new portal conversation, and
no pass or reply offers a site switch: a conversation is bound to its site."""

from __future__ import annotations

import pytest

from strategist.ai.agents.frame import _FRAME_INSTRUCTIONS
from strategist.ai.conversation._turn_helpers import _extract_chunk
from strategist.ai.graph._lead_capture import LeadRunCapture
from strategist.ai.graph._lead_facts import show_the_facts
from strategist.ai.graph.runtime import AgentDeps
from strategist.ai.lead import frame_dispatch
from strategist.ai.lead._lead_instructions import LEAD_INSTRUCTIONS
from strategist.ai.lead.deltas import FrameResult
from strategist.ai.lead.frame_dispatch import run_frame
from strategist.ai.lead.sub_agent_tools import LeadDeps
from strategist.domain.pending_plan import PendingPlan
from strategist.domain.strategy.constraints import ConstraintKind
from strategist.domain.strategy.operational_spec import Criterion, OperationalSpec
from strategist.domain.strategy.questions import SlotQuestion
from strategist.tests.unit.ai.lead.conftest import lead_deps, pipeline_state


def _flat(text: str) -> str:
    return " ".join(text.split())


def test_the_lead_gives_the_portal_sentence_and_offers_no_switch() -> None:
    lead = _flat(LEAD_INSTRUCTIONS)

    assert "**A request only another site answers opens there.**" in lead
    assert (
        "A conversation is bound to its site, so never offer, ask about or confirm "
        "a site switch, in prose or on a card." in lead
    )
    assert "give that sentence word for word, link included" in lead


def test_frame_records_no_question_for_a_portal_only_transform() -> None:
    frame = _flat(_FRAME_INSTRUCTIONS)

    assert (
        "Bind the organism the request names even when the sheet does not list "
        "it: a transform to an organism this site's transform does not reach is "
        "refused, and the reply sends the researcher to the portal: bind nothing "
        "for it and ask no question about it." in frame
    )
    assert "word for word" not in frame
    assert "Switching sites" not in frame


_ROUTE = (
    "This needs the VEuPathDB Portal, where one strategy holds both organisms. "
    "[Open a new conversation there](/strategist/veupathdb/conversation); this "
    "conversation stays on PlasmoDB."
)
_SWITCH = SlotQuestion(
    question=(
        "Would you like to continue this mapping in the VEuPathDB Portal, where "
        "Plasmodium falciparum 3D7 and Toxoplasma gondii ME49 can be held in one "
        "strategy?"
    ),
    dimension=ConstraintKind.ORGANISM,
    recommended_value="Continue in the VEuPathDB Portal",
)


def _portal_only_pass(monkeypatch: pytest.MonkeyPatch, question: bool) -> None:
    """A pass the organism refusal sent to the portal, binding nothing."""

    async def _stub(*, agent_deps: AgentDeps, **_kwargs: object) -> FrameResult:
        agent_deps.agent_state.portal_route = _ROUTE
        return FrameResult(
            disposition="needs_user",
            open_questions=[_SWITCH] if question else [],
        )

    monkeypatch.setattr(frame_dispatch, "stream_sub_agent", _stub)


def _seeded() -> LeadDeps:
    deps = lead_deps(
        pipeline_state(user_prompt="Carry these to Toxoplasma gondii ME49.")
    )
    deps.state.domain.operational_spec = OperationalSpec(
        goal="signal peptide genes",
        criteria=[
            Criterion(
                id="c_sp", text="signal peptide", search_name="GenesWithSignalPeptide"
            )
        ],
    )
    return deps


@pytest.mark.parametrize("question", [True, False])
async def test_a_pass_sent_to_the_portal_answers_with_the_sentence_and_asks_nothing(
    monkeypatch: pytest.MonkeyPatch, question: bool
) -> None:
    _portal_only_pass(monkeypatch, question)
    deps = _seeded()

    result = await run_frame(
        deps=deps,
        parent_tool_call_id="call_frame_1",
        work_order="carry the genes to Toxoplasma gondii ME49",
    )

    assert result == FrameResult(
        disposition="needs_user",
        route=_ROUTE,
        pending_plan=PendingPlan(
            text="- [c_sp] signal peptide has no step on the strategy yet.",
            waits_on="answer",
        ),
    )
    assert deps.state.domain.open_questions == []


async def test_a_pass_that_bound_more_carries_the_sentence_beside_its_notes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _stub(*, agent_deps: AgentDeps, **_kwargs: object) -> FrameResult:
        agent_deps.agent_state.portal_route = _ROUTE
        agent_deps.agent_state.operational_spec_draft.criteria.append(
            Criterion(id="c_tm", text="2 to 99 TM domains", search_name="GenesByTM")
        )
        return FrameResult(disposition="spec_ready")

    monkeypatch.setattr(frame_dispatch, "stream_sub_agent", _stub)
    deps = lead_deps(pipeline_state(user_prompt="Find TM genes and carry them."))

    result = await run_frame(
        deps=deps,
        parent_tool_call_id="call_frame_1",
        work_order="find the genes and carry them to Toxoplasma gondii ME49",
    )

    assert result == FrameResult(
        disposition="spec_ready",
        route=_ROUTE,
        pending_plan=PendingPlan(
            text="- [c_tm] 2 to 99 TM domains has no step on the strategy yet.",
            waits_on="build",
        ),
    )


async def test_the_reply_vouches_for_the_portal_link(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _portal_only_pass(monkeypatch, question=False)
    deps = _seeded()
    await run_frame(
        deps=deps,
        parent_tool_call_id="call_frame_1",
        work_order="carry the genes to Toxoplasma gondii ME49",
    )
    written: list[object] = []

    show_the_facts(written.append, deps, LeadRunCapture())

    chunks = [c for p in written if (c := _extract_chunk(p)) is not None]
    assert [c["data"] for c in chunks if c["type"] == "data-reply-links"] == [
        {"links": ["https://qa.veupathdb.org/veupathdb.qa/app/strategist/conversation"]}
    ]
