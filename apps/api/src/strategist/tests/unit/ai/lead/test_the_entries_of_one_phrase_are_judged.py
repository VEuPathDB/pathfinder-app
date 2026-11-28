from __future__ import annotations

import asyncio
from collections.abc import Iterator
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

import pytest
from assistant_core.quota import QuotaStatus
from sqlalchemy.ext.asyncio import AsyncSession
from veupathdb.domain.parameters import MultiPickValue
from veupathdb_mcp.catalog import (
    DecisionRequest,
    DecisionResponse,
    post_decision,
    use_decisions_transport,
)

from strategist.ai.capabilities import decisions_spend
from strategist.ai.graph.runtime import AgentDeps
from strategist.ai.graph.state import StrategyDomainState
from strategist.ai.lead import entry_reader, frame_dispatch
from strategist.ai.lead.deltas import FrameResult
from strategist.ai.lead.entry_reader import judge_the_entries
from strategist.ai.lead.frame_dispatch import run_frame
from strategist.ai.lead.frame_requirements import questions_for_the_card
from strategist.ai.lead.sub_agent_tools import LeadDeps
from strategist.domain.strategy.build_blocker import CardWaits, build_blocker
from strategist.domain.strategy.chosen_entries import ENTRY_FLOOR
from strategist.domain.strategy.constraints import (
    Constraint,
    ConstraintKind,
    ConstraintSource,
)
from strategist.domain.strategy.operational_spec import (
    BoundValue,
    Criterion,
    Measurement,
    OperationalSpec,
    RequirementLink,
    SpecStructure,
    StructureNode,
    ValueSource,
)
from strategist.domain.strategy.question_options import SetValues
from strategist.domain.strategy.questions import OpenQuestion
from strategist.platform.config import get_settings
from strategist.tests._support.run_context import turn_runtime
from strategist.tests.unit.ai.lead.conftest import pipeline_state

MESSAGE = (
    "Plasmodium knowlesi strain H genes with a Plasmodium-specific domain that "
    "have no ortholog in Homo sapiens."
)
PHRASE = "a Plasmodium-specific domain"
DOMAINS = "domain_typeahead"
LABELS = {
    "PF09717": "PF09717 : Plasmodium falciparum domain of unknown function (CPW_WPC)",
    "PF09687": "PF09687 : Plasmodium RESA N-terminal",
    "PF12319": "PF12319 : Tryptophan-Threonine-rich plasmodium antigen C terminal",
    "PF18680": "PF18680 : Plasmodium host cell traversal SPECT1",
    "PF11567": "PF11567 : Plasmodium falciparum UIS3 membrane protein",
}
SIX = ["PF09717", "PF05795", "PF09687", "PF12319", "PF18680", "PF11567"]
SPENT = QuotaStatus(
    used_usd=Decimal("2.000000"),
    limit_usd=Decimal("2.0"),
    total_tokens=900,
    percent=1.0,
    resets_at=datetime(2026, 11, 1, tzinfo=UTC),
)

ORGANISM = Constraint(
    id="r_organism",
    kind=ConstraintKind.ORGANISM,
    requested_value="Plasmodium knowlesi strain H",
    label="organism",
    source=ConstraintSource.USER_EXPLICIT,
    quote="Plasmodium knowlesi strain H",
)
DOMAIN = Constraint(
    id="r_domain",
    kind=ConstraintKind.PROPERTY,
    requested_value="Plasmodium-specific domain",
    label="domain",
    source=ConstraintSource.USER_EXPLICIT,
    quote=PHRASE,
)


def _spec(entries: list[str], source: ValueSource = "chosen") -> OperationalSpec:
    criterion = Criterion(
        id="c_domain",
        text="P. knowlesi H genes with a Plasmodium-specific Pfam domain",
        search_name="GenesByInterproDomain",
        record_class="transcript",
        answers=[
            RequirementLink(requirement=ORGANISM.id, param="organism"),
            RequirementLink(requirement=DOMAIN.id, param=DOMAINS),
        ],
        resolved_params={
            "organism": BoundValue(
                value=MultiPickValue(values=["Plasmodium knowlesi strain H"]),
                source="stated",
            ),
            DOMAINS: BoundValue(
                value=MultiPickValue(values=entries),
                source=source,
                display_name="Domain",
            ),
        },
        param_display_names={DOMAINS: "Domain"},
        measurements=[
            Measurement(
                kind="vocabulary_label", param=DOMAINS, reading=term, label=label
            )
            for term, label in LABELS.items()
            if term in entries
        ],
    )
    return OperationalSpec(
        criteria=[criterion],
        structure=SpecStructure(
            root=StructureNode(kind="leaf", criterion_id="c_domain")
        ),
    )


class _Reads:
    def __init__(self, choice: str, confidence: float) -> None:
        self.choice = choice
        self.confidence = confidence
        self.asked: list[DecisionRequest] = []

    async def __call__(self, request: DecisionRequest) -> DecisionResponse | None:
        self.asked.append(request)
        return DecisionResponse.model_validate(
            {
                "answers": [
                    {
                        "type": "choice",
                        "name": "entries",
                        "choice": self.choice,
                        "probabilities": [
                            {"value": self.choice, "probability": self.confidence}
                        ],
                        "confidence": self.confidence,
                    }
                ]
            }
        )


class _Budget:
    def __init__(self) -> None:
        self.spent: QuotaStatus | None = None

    async def __call__(
        self, session: AsyncSession, user_id: UUID
    ) -> QuotaStatus | None:
        del session, user_id
        return self.spent


@pytest.fixture
def budget(monkeypatch: pytest.MonkeyPatch) -> Iterator[_Budget]:
    settings = get_settings()
    monkeypatch.setattr(settings, "strategist_chat_provider", "default")
    monkeypatch.setattr(settings, "openai_api_key", "sk-deployment-entry-key")
    held = _Budget()
    monkeypatch.setattr(decisions_spend, "spent_deployment_budget", held)
    yield held
    use_decisions_transport(post_decision)


def _deps(spec: OperationalSpec) -> LeadDeps:
    domain = StrategyDomainState(
        requirements=[ORGANISM, DOMAIN],
        operational_spec=spec,
        original_request=MESSAGE,
    )
    state = pipeline_state(user_prompt=MESSAGE, domain=domain)
    return LeadDeps(
        state=state,
        intent=None,
        runtime=turn_runtime(db_session_factory=AsyncSession, user_id=state.user_id),
        retrieved_memories=[],
    )


async def _asked(spec: OperationalSpec, reads: _Reads | None) -> list[OpenQuestion]:
    if reads is not None:
        use_decisions_transport(reads)
    deps = _deps(spec)
    await judge_the_entries(spec, deps)
    return questions_for_the_card(deps, FrameResult(), [])


def _offered(question: OpenQuestion) -> list[tuple[str, list[str]]]:
    found: list[tuple[str, list[str]]] = []
    for option in question.options:
        match option.binding:
            case SetValues(params=params):
                found.append((option.label, list(params[DOMAINS])))
            case _:
                pytest.fail(f"an option binds something else: {option.binding}")
    return found


@pytest.mark.usefixtures("budget")
async def test_an_open_phrase_asks_the_card_with_every_entry() -> None:
    spec = _spec(SIX)
    asked = await _asked(spec, _Reads("open", 0.9))
    assert [q.question for q in asked] == [f'Which Domain entry does "{PHRASE}" mean?']
    assert _offered(asked[0]) == [
        *((f"Domain {LABELS.get(t, t)}", [t]) for t in SIX),
        ("Any of the 6 entries", SIX),
    ]
    assert asked[0].binds_into(spec) is True
    blocker = build_blocker(spec, asked, [])
    assert blocker == CardWaits(questions=asked)


@pytest.mark.usefixtures("budget")
async def test_a_sure_all_keeps_the_bind() -> None:
    reads = _Reads("all", ENTRY_FLOOR)
    assert await _asked(_spec(SIX), reads) == []
    assert len(reads.asked) == 1


@pytest.mark.usefixtures("budget")
async def test_an_all_below_the_floor_asks() -> None:
    asked = await _asked(_spec(SIX), _Reads("all", ENTRY_FLOOR - 0.01))
    assert [q.criterion_id for q in asked] == ["c_domain"]


@pytest.mark.usefixtures("budget")
async def test_a_phrase_that_names_one_entry_asks_which() -> None:
    asked = await _asked(_spec(SIX), _Reads("one", 0.97))
    assert [q.requirement_ids for q in asked] == [[DOMAIN.id]]


@pytest.mark.usefixtures("budget")
async def test_no_answer_asks() -> None:
    async def _unanswered(request: DecisionRequest) -> DecisionResponse | None:
        del request
        return None

    use_decisions_transport(_unanswered)
    asked = await _asked(_spec(SIX), None)
    assert [q.criterion_id for q in asked] == ["c_domain"]


@pytest.mark.usefixtures("budget")
async def test_a_hung_service_asks_within_the_budget(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _hung(request: DecisionRequest) -> DecisionResponse | None:
        del request
        await asyncio.sleep(10)
        return None

    monkeypatch.setattr(entry_reader, "ENTRY_TIMEOUT_SECONDS", 0.05)
    use_decisions_transport(_hung)
    asked = await _asked(_spec(SIX), None)
    assert [q.criterion_id for q in asked] == ["c_domain"]


async def test_a_deployment_without_an_openai_key_asks_without_a_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "strategist_chat_provider", "default")
    monkeypatch.setattr(settings, "openai_api_key", "")
    reads = _Reads("all", 0.99)
    use_decisions_transport(reads)
    try:
        asked = await _asked(_spec(SIX), None)
    finally:
        use_decisions_transport(post_decision)
    assert ([q.criterion_id for q in asked], reads.asked) == (["c_domain"], [])


async def test_a_spent_allowance_asks_without_a_call(budget: _Budget) -> None:
    budget.spent = SPENT
    reads = _Reads("all", 0.99)
    asked = await _asked(_spec(SIX), reads)
    assert ([q.criterion_id for q in asked], reads.asked) == (["c_domain"], [])


@pytest.mark.usefixtures("budget")
async def test_entries_the_request_states_are_not_judged() -> None:
    reads = _Reads("open", 0.99)
    asked = await _asked(_spec(["PF00069", "PF07714"], source="stated"), reads)
    assert (asked, reads.asked) == ([], [])


@pytest.mark.usefixtures("budget")
async def test_one_chosen_entry_is_not_judged() -> None:
    reads = _Reads("open", 0.99)
    asked = await _asked(_spec(["PF09717"]), reads)
    assert (asked, reads.asked) == ([], [])


@pytest.mark.usefixtures("budget")
async def test_a_rebind_of_the_same_entries_in_one_turn_asks_once() -> None:
    reads = _Reads("open", 0.9)
    use_decisions_transport(reads)
    spec = _spec(SIX)
    deps = _deps(spec)
    await judge_the_entries(spec, deps)
    await judge_the_entries(_spec(list(reversed(SIX))), deps)
    assert len(reads.asked) == 1
    assert len(questions_for_the_card(deps, FrameResult(), [])) == 1


@pytest.mark.usefixtures("budget")
async def test_the_request_names_the_phrase_and_every_label() -> None:
    reads = _Reads("open", 0.9)
    await _asked(_spec(SIX), reads)
    listed = "\n".join(f"- {LABELS.get(t, t)}" for t in SIX)
    assert reads.asked[0].input == (
        f"## The researcher's phrase\n{PHRASE}\n\n"
        f"## The Domain entries a lookup of it found\n{listed}"
    )


@pytest.mark.parametrize(
    ("choice", "ends"),
    [
        ("open", ("needs_user", [f'Which Domain entry does "{PHRASE}" mean?'])),
        ("all", ("spec_ready", [])),
    ],
)
async def test_a_frame_pass_reads_the_entries_it_bound(
    monkeypatch: pytest.MonkeyPatch,
    budget: _Budget,
    choice: str,
    ends: tuple[str, list[str]],
) -> None:
    del budget

    async def _bound(**kwargs: Any) -> FrameResult:
        agent_deps: AgentDeps = kwargs["agent_deps"]
        agent_deps.agent_state.operational_spec_draft = _spec(SIX)
        return FrameResult(disposition="spec_ready")

    monkeypatch.setattr(frame_dispatch, "stream_sub_agent", _bound)
    use_decisions_transport(_Reads(choice, 0.9))
    deps = _deps(OperationalSpec())
    deps.state.domain.operational_spec = None

    result = await run_frame(deps=deps, parent_tool_call_id="t1", work_order="frame")

    match result:
        case FrameResult(disposition=disposition, card_questions=cards):
            assert (disposition, [c.prompt for c in cards]) == ends
        case _:
            pytest.fail("the pass returns a result")
    domain = deps.state.domain
    blocker = build_blocker(domain.operational_spec, domain.open_questions, [])
    waits = "card_waits" if choice == "open" else "nothing"
    assert ("nothing" if blocker is None else blocker.kind) == waits


async def test_a_mock_deployment_keeps_the_bind(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(get_settings(), "strategist_chat_provider", "mock")
    deps = _deps(_spec(SIX))
    await judge_the_entries(_spec(SIX), deps)
    assert questions_for_the_card(deps, FrameResult(), []) == []
