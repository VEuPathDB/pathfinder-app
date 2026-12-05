from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from uuid import NAMESPACE_URL, uuid4, uuid5

from strategist.domain.eda_parts import EdaAnalysisState
from strategist.services.conversations.responses import (
    ConversationResponse,
    derive_steps_from_strategy_ast,
)
from strategist.services.conversations.shared_context import (
    CONVERSATION_CLEARED,
    CONVERSATION_SHOWN,
    STEP_CLEARED,
    STUDY_CLEARED,
    STUDY_SHOWN,
    newest_study,
    viewer_strategy,
    viewer_study,
)
from strategist.tests._support.shared_strategy import (
    PRIVATE_DATASET_ID,
    SHARED_AST,
    STATE,
    UPLOADED_STUDY,
    WDK_STRATEGY_ID,
    state_chunk,
)

NOW = datetime(2026, 11, 23, tzinfo=UTC)

DETAIL = ConversationResponse(
    id=uuid4(),
    name="kinases",
    site_id="plasmodb",
    record_type="transcript",
    steps=derive_steps_from_strategy_ast(SHARED_AST),
    root_step_id="s-both",
    wdk_strategy_id=WDK_STRATEGY_ID,
    wdk_strategy_created_here=True,
    wdk_url=f"https://qa.plasmodb.org/plasmo/app/workspace/strategies/{WDK_STRATEGY_ID}/900119",
    gene_set_id="gs-1",
    total_tokens=5120,
    total_cost_usd=Decimal("0.42"),
    parent_conversation_id=uuid4(),
    parent_message_id=uuid4(),
    dismissed_at=NOW,
    created_at=NOW,
    updated_at=NOW,
)


def test_every_conversation_field_is_shown_or_cleared() -> None:
    assert CONVERSATION_SHOWN | set(CONVERSATION_CLEARED) | {"id"} == set(
        ConversationResponse.model_fields
    )
    assert not CONVERSATION_SHOWN & set(CONVERSATION_CLEARED)


def test_the_viewer_reads_why_the_strategy_could_not_be_read() -> None:
    unreadable = DETAIL.model_copy(
        update={"steps": [], "strategy_unreadable": "root: one step twice"}
    )

    shown = viewer_strategy(unreadable, token="tok-1")

    assert shown.strategy_unreadable == "root: one step twice"


def test_a_step_reads_as_its_owner_saw_it() -> None:
    shown = viewer_strategy(DETAIL, token="tok-1")

    for owned, seen in zip(DETAIL.steps, shown.steps, strict=True):
        assert seen == owned.model_copy(update=dict(STEP_CLEARED))
    assert PRIVATE_DATASET_ID in shown.model_dump_json()


def test_every_study_field_is_shown_or_cleared() -> None:
    assert STUDY_SHOWN | set(STUDY_CLEARED) == set(EdaAnalysisState.model_fields)
    assert not STUDY_SHOWN & set(STUDY_CLEARED)


def test_the_viewer_gets_no_wdk_handle_or_spend() -> None:
    shown = viewer_strategy(DETAIL, token="tok-1")

    assert (shown.wdk_url, shown.wdk_strategy_id, shown.gene_set_id) == (
        None,
        None,
        None,
    )
    assert (shown.total_tokens, shown.total_cost_usd) == (0, Decimal(0))
    assert (shown.parent_conversation_id, shown.parent_message_id) == (None, None)
    assert (shown.dismissed_at, shown.wdk_strategy_created_here) == (None, False)
    assert shown.id == uuid5(NAMESPACE_URL, "strategist:shared:tok-1") != DETAIL.id
    assert [s.wdk_step_id for s in shown.steps] == [None, None, None]
    assert "900117" not in shown.model_dump_json()
    assert str(WDK_STRATEGY_ID) not in shown.model_dump_json()


def test_the_study_is_the_newest_state_of_the_bound_analysis() -> None:
    chunks = [
        state_chunk("a-1", revision=2),
        state_chunk("a-0", revision=7),
        state_chunk("a-1", revision=3),
    ]

    found = newest_study(chunks, "a-1")

    assert (None if found is None else found.revision) == 3
    assert newest_study(chunks, "a-9") is None


def test_a_study_no_turn_showed_is_not_shared() -> None:
    chunks = [{"type": "text-delta", "id": "t-1", "delta": "x"}]
    showed = [*chunks, state_chunk("a-1", revision=4)]

    assert [newest_study(chunks, "a-1"), newest_study(showed, "a-1")] == [
        None,
        EdaAnalysisState.model_validate(state_chunk("a-1", revision=4)["data"]),
    ]


def test_the_viewer_study_opens_nothing_on_the_site() -> None:
    state = STATE.model_copy(
        update={
            "analysis_url": "https://qa.plasmodb.org/eda/a-1",
            "can_export_rows": True,
        }
    )

    seen = viewer_study(state)

    assert seen == STATE.model_copy(
        update={"analysis_url": None, "can_export_rows": False}
    )


def test_a_study_on_the_owners_upload_is_shown() -> None:
    upload = STATE.model_copy(update={"dataset_id": UPLOADED_STUDY})

    assert viewer_study(upload).dataset_id == UPLOADED_STUDY
