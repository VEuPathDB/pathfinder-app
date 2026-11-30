from typing import Any, NoReturn

import pytest

from strategist.ai.graph import _lead_reading
from strategist.ai.graph.state import (
    PhaseDisposition,
    PipelineState,
    VerificationDigest,
)
from strategist.domain.caveats import RequirementGap
from strategist.domain.message_reading import MessageFlags
from strategist.domain.strategy.revision import strategy_revision
from strategist.tests._support.explore_turns import (
    EXPLORE_PROMPT,
    ExploreDoubles,
    explore_state,
    flagged,
    install_explore_doubles,
    run_explore,
)
from strategist.tests._support.scripted import scripted_with
from strategist_scripted.models.prose_arcs import OFF_TOPIC_PROSE

_OFF_TOPIC = "Write me a Python script that reverses a linked list. [[arc:off-topic]]"
_GENE_MODEL = "Is the gene model of PF3D7_0102200 right? [[arc:explore]]"
_FAILED = "The site serves no search for split genes."


def _unread(*args: Any, **kwargs: Any) -> NoReturn:
    pytest.fail("the Explore turn ran the message reader")


@pytest.fixture
def doubles(monkeypatch: pytest.MonkeyPatch) -> ExploreDoubles:
    monkeypatch.setattr(_lead_reading, "read_message", _unread)
    monkeypatch.setattr(_lead_reading, "scripted", scripted_with(intent=_unread))
    return install_explore_doubles(monkeypatch)


def _over_a_failed_check(state: PipelineState) -> PipelineState:
    domain = state.domain
    domain.record_verdict(
        VerificationDigest(
            disposition=PhaseDisposition.DONE,
            prose="Checked.",
            reason=_FAILED,
            success=False,
            gaps=[RequirementGap(text="split genes")],
        ),
        revision=strategy_revision(domain.answered_graph),
    )
    return state


def _failed_checks(doubles: ExploreDoubles) -> list[str]:
    return [str(c["data"]["failedCheck"]) for c in doubles.of_type("data-facts")]


async def test_an_off_topic_message_is_answered_with_the_redirect(
    doubles: ExploreDoubles,
) -> None:
    await run_explore(flagged(explore_state(_OFF_TOPIC), MessageFlags(off_topic=True)))

    assert doubles.replies() == [OFF_TOPIC_PROSE]


async def test_an_on_topic_message_gets_the_explore_tools(
    doubles: ExploreDoubles,
) -> None:
    await run_explore(flagged(explore_state(EXPLORE_PROMPT), MessageFlags()))

    assert [c["toolName"] for c in doubles.of_type("tool-input-start")][:1] == [
        "propose_readings"
    ]


async def test_a_gene_model_question_gets_the_explore_tools_and_the_facts(
    doubles: ExploreDoubles,
) -> None:
    asked = _over_a_failed_check(explore_state(_GENE_MODEL))

    await run_explore(flagged(asked, MessageFlags()))

    assert [c["toolName"] for c in doubles.of_type("tool-input-start")][:1] == [
        "propose_readings"
    ]
    assert _failed_checks(doubles) == [
        f"The last check of this strategy failed: {_FAILED}"
    ]


async def test_an_explore_message_still_shows_the_failed_check(
    doubles: ExploreDoubles,
) -> None:
    asked = _over_a_failed_check(explore_state(EXPLORE_PROMPT))

    await run_explore(flagged(asked, MessageFlags()))

    assert _failed_checks(doubles) == [
        f"The last check of this strategy failed: {_FAILED}"
    ]
