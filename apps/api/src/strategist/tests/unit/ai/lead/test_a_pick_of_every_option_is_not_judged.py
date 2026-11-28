from __future__ import annotations

from collections.abc import Iterator

import pytest
from sqlalchemy.ext.asyncio import AsyncSession
from veupathdb.domain.parameters import MultiPickValue, SinglePickValue
from veupathdb_mcp.catalog import (
    DecisionRequest,
    DecisionResponse,
    post_decision,
    use_decisions_transport,
)

from strategist.ai.capabilities import decisions_spend
from strategist.ai.graph.state import StrategyDomainState
from strategist.ai.lead.deltas import FrameResult
from strategist.ai.lead.entry_reader import judge_the_entries
from strategist.ai.lead.frame_requirements import questions_for_the_card
from strategist.ai.lead.sub_agent_tools import LeadDeps
from strategist.domain.strategy.chosen_entries import chosen_entries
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
)
from strategist.platform.config import get_settings
from strategist.tests._support.run_context import turn_runtime
from strategist.tests.unit.ai.lead.conftest import pipeline_state

MESSAGE = "Leishmania infantum JPCM5 genes expressed in promastigotes."
SAMPLES = "samples_percentile_generic"
HOURS = ["0 hr", "2 hr", "5 hr", "10 hr", "24 hr", "48 hr", "72 hr", "120 hr"]
EXPRESSED = Constraint(
    id="r_expressed",
    kind=ConstraintKind.PROPERTY,
    requested_value="expressed in promastigotes",
    label="expression",
    source=ConstraintSource.USER_EXPLICIT,
    quote="expressed in promastigotes",
)
EVERY = Measurement(kind="every_option_taken", param=SAMPLES, reading="all 8 options")
ONE_LEFT_OUT = Measurement(
    kind="options_not_taken", param=SAMPLES, unchosen=["120 hr"], unchosen_count=1
)
UNREAD = Measurement(kind="bound_count", param=SAMPLES, reading="[]")
SLOW = Measurement(
    kind="not_measurable",
    param=SAMPLES,
    reading="the site counts this search too slowly to count its other readings",
)


def _spec(
    picks: list[str], measured: list[Measurement], count: int | None
) -> OperationalSpec:
    criterion = Criterion(
        id="c_promastigote",
        text="L. infantum JPCM5 genes expressed in promastigotes",
        search_name=(
            "GenesByMicroarraylinfJPCM5_microarrayExpression_Myler_"
            "promastigote_RSRCPercentile"
        ),
        record_class="transcript",
        answers=[RequirementLink(requirement=EXPRESSED.id, param=SAMPLES)],
        resolved_params={
            SAMPLES: BoundValue(value=MultiPickValue(values=picks), source="chosen"),
            "any_or_all": BoundValue(
                value=SinglePickValue(value="any"), source="chosen"
            ),
        },
        param_display_names={SAMPLES: "Samples"},
        measurements=measured,
        result_count=count,
    )
    return OperationalSpec(
        criteria=[criterion],
        structure=SpecStructure(
            root=StructureNode(kind="leaf", criterion_id=criterion.id)
        ),
    )


class _Asked:
    def __init__(self) -> None:
        self.asked: list[DecisionRequest] = []

    async def __call__(self, request: DecisionRequest) -> DecisionResponse | None:
        self.asked.append(request)
        return None


@pytest.fixture
def asked(monkeypatch: pytest.MonkeyPatch) -> Iterator[_Asked]:
    settings = get_settings()
    monkeypatch.setattr(settings, "strategist_chat_provider", "default")
    monkeypatch.setattr(settings, "openai_api_key", "sk-deployment-entry-key")

    async def _unspent(session: AsyncSession, user_id: object) -> None:
        del session, user_id

    monkeypatch.setattr(decisions_spend, "spent_deployment_budget", _unspent)
    held = _Asked()
    use_decisions_transport(held)
    yield held
    use_decisions_transport(post_decision)


async def _card(spec: OperationalSpec) -> list[str]:
    domain = StrategyDomainState(
        requirements=[EXPRESSED], operational_spec=spec, original_request=MESSAGE
    )
    state = pipeline_state(user_prompt=MESSAGE, domain=domain)
    deps = LeadDeps(
        state=state,
        intent=None,
        runtime=turn_runtime(db_session_factory=AsyncSession, user_id=state.user_id),
        retrieved_memories=[],
    )
    await judge_the_entries(spec, deps)
    return [q.criterion_id for q in questions_for_the_card(deps, FrameResult(), [])]


@pytest.mark.parametrize(
    ("measured", "count"),
    [([EVERY], 3016), ([EVERY, SLOW], 3016), ([EVERY, UNREAD], None)],
    ids=["counted", "slow_search", "no_count"],
)
async def test_a_pick_of_every_option_is_not_judged(
    asked: _Asked, measured: list[Measurement], count: int | None
) -> None:
    card = await _card(_spec(HOURS, measured, count))
    assert (card, asked.asked) == ([], [])


@pytest.mark.parametrize(
    ("picks", "measured", "count"),
    [(HOURS[:-1], [ONE_LEFT_OUT], 2900), (HOURS, [], None)],
    ids=["one_left_out", "vocabulary_unread"],
)
async def test_a_pick_not_read_as_every_option_is_judged(
    asked: _Asked, picks: list[str], measured: list[Measurement], count: int | None
) -> None:
    card = await _card(_spec(picks, measured, count))
    assert (card, len(asked.asked)) == (["c_promastigote"], 1)


def test_the_entries_name_only_a_pick_that_leaves_options_out() -> None:
    found = chosen_entries(_spec(HOURS, [EVERY], 3016), [EXPRESSED])
    kept = chosen_entries(_spec(HOURS[:-1], [ONE_LEFT_OUT], 2900), [EXPRESSED])
    assert ([c.entries for c in found], [c.entries for c in kept]) == ([], [HOURS[:-1]])
