"""Two UAT gaps in what the conversation DTOs carry.

1. The saved-strategy library lists name + step count only, so the description
   the "Save as reusable strategy" dialog collects is write-only. The list view
   is built by ``build_conversation_summary``, which never read it back.
2. Nothing on either DTO identified *which* strategy state a response describes,
   so the chat transcript could not tell that its quoted counts predate a later
   edit.
"""

from datetime import UTC, datetime
from uuid import uuid4

from assistant_core.persistence.models import Conversation
from veupathdb.domain.strategy import StrategyAst

from strategist.domain.modes import KeptThreadMode
from strategist.domain.strategy.revision import strategy_revision
from strategist.persistence.models import ConversationStrategyView
from strategist.services.conversations.responses import (
    build_conversation_response,
    build_conversation_summary,
)

AUTO = KeptThreadMode()


def _ast(fold_change: str = "1", description: str | None = None) -> StrategyAst:
    return StrategyAst.model_validate(
        {
            "recordType": "transcript",
            "description": description,
            "root": {
                "id": "step_a",
                "searchName": "GenesByRNASeqEvidence",
                "parameters": {
                    "fold_change": {"type": "string", "value": fold_change},
                },
            },
        },
    )


def _thread(
    ast: StrategyAst | None,
    *,
    created_here: bool = False,
    wdk_strategy_id: int | None = None,
) -> tuple[Conversation, ConversationStrategyView]:
    now = datetime.now(UTC)
    conversation = Conversation(
        id=uuid4(),
        user_id=uuid4(),
        assistant_id="strategist",
        site_id="plasmodb",
        name="Gametocyte markers",
        created_at=now,
        updated_at=now,
    )
    strategy = ConversationStrategyView(
        wdk_strategy_id=wdk_strategy_id,
        wdk_strategy_created_here=created_here,
        is_saved=True,
        step_count=1,
        gene_set_auto_imported=False,
        imported_saved_strategy_ids=[],
        estimated_size=None,
        strategy_ast=(
            ast.model_dump(by_alias=True, exclude_none=True, mode="json")
            if ast is not None
            else {}
        ),
    )
    return conversation, strategy


def test_summary_surfaces_the_saved_strategy_description() -> None:
    thread = _thread(_ast(description="Reusable gametocyte baseline."))
    assert (
        build_conversation_summary(*thread).description
        == "Reusable gametocyte baseline."
    )


def test_summary_description_is_none_without_one() -> None:
    assert build_conversation_summary(*_thread(_ast())).description is None


def test_summary_survives_a_conversation_with_no_strategy() -> None:
    summary = build_conversation_summary(*_thread(None))
    assert summary.description is None
    assert summary.strategy_revision == ""


def test_both_dtos_report_the_same_revision() -> None:
    thread = _thread(_ast())
    expected = strategy_revision(_ast())
    assert build_conversation_summary(*thread).strategy_revision == expected
    assert build_conversation_response(*thread, kept=AUTO).strategy_revision == expected


def test_the_detail_carries_the_threads_mode_and_the_summary_none() -> None:
    thread = _thread(_ast())
    detail = build_conversation_response(
        *thread, kept=KeptThreadMode(mode="explore", build_agent="single")
    )
    summary = build_conversation_summary(*thread)
    assert (detail.mode, detail.build_agent, summary.mode, summary.build_agent) == (
        "explore",
        "single",
        None,
        None,
    )


def test_editing_a_parameter_moves_the_revision() -> None:
    before = build_conversation_response(
        *_thread(_ast("1")), kept=AUTO
    ).strategy_revision
    after = build_conversation_response(
        *_thread(_ast("2")), kept=AUTO
    ).strategy_revision
    assert before != after


def test_the_response_says_who_created_the_veupathdb_strategy() -> None:
    """The delete modal names whose strategy it removes, so the DTO carries it."""
    built_here = build_conversation_response(
        *_thread(_ast(), created_here=True), kept=AUTO
    )
    opened_here = build_conversation_response(
        *_thread(_ast(), created_here=False), kept=AUTO
    )

    assert built_here.wdk_strategy_created_here is True
    assert opened_here.wdk_strategy_created_here is False


def test_both_dtos_open_the_result_list_of_the_pushed_root() -> None:
    ast = _ast().model_copy(update={"wdk_step_ids": {"step_a": 227289210}})
    thread = _thread(ast, wdk_strategy_id=214647970)
    url = (
        "https://qa.plasmodb.org/plasmo.qa/app/workspace/strategies/"
        "214647970/227289210/summary:_default"
    )

    assert (
        build_conversation_response(*thread, kept=AUTO).wdk_url,
        build_conversation_summary(*thread).wdk_url,
    ) == (url, url)


def test_a_strategy_whose_root_is_not_pushed_opens_its_page() -> None:
    thread = _thread(_ast(), wdk_strategy_id=214647970)

    assert build_conversation_response(*thread, kept=AUTO).wdk_url == (
        "https://qa.plasmodb.org/plasmo.qa/app/workspace/strategies/214647970"
    )
