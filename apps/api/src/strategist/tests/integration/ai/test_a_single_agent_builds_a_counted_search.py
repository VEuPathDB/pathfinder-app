from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from uuid import UUID

import pydantic_ai.models
import pytest
from assistant_core.persistence.models import ConversationEvent
from assistant_core.platform.db import async_session_factory
from sqlalchemy import select
from veupathdb.auth_context import veupathdb_auth_token_ctx
from veupathdb.domain.strategy import StrategyAst, walk

from strategist.devtools.chat import RunArgs, drive_run, parse_run_args
from strategist.domain.follow_ups import FOLLOW_UPS_PART, FollowUpRows
from strategist.evals.scoring import root_count
from strategist.persistence.repositories.conversation import ConversationRepository
from strategist.platform.config import get_settings
from strategist.services.experiment.search_reads import search_count
from strategist.services.experiment.variant_comparison import VariantSpec
from strategist.services.strategies.sheet_params import SearchSheet, search_sheet
from strategist.tests._support.decisions import OFFLINE_OPENAI_KEY

pytestmark = [pytest.mark.live_wdk, pytest.mark.live_model]

_SITE = "plasmodb"
_PROMPT = "Find Plasmodium falciparum 3D7 genes with a predicted signal peptide"
_BROAD_PROMPT = (
    "P. falciparum 3D7 genes that are secreted, expressed in blood stages and "
    "conserved across Plasmodium"
)
_TOKEN_VARIABLE = "STRATEGIST_LIVE_WDK_TOKEN"
_LUNA = "openai:gpt-6-luna"


@pytest.fixture
def single_agent_deployment(
    monkeypatch: pytest.MonkeyPatch, require_wdk_creds: str
) -> Iterator[None]:
    if get_settings().openai_api_key in {"", OFFLINE_OPENAI_KEY}:
        pytest.skip("OPENAI_API_KEY is not set; the live_model lane needs it")
    monkeypatch.setenv("STRATEGIST_CHAT_PROVIDER", "default")
    monkeypatch.setenv(_TOKEN_VARIABLE, require_wdk_creds)
    monkeypatch.setattr(pydantic_ai.models, "ALLOW_MODEL_REQUESTS", True)
    get_settings.cache_clear()
    monkeypatch.setattr(get_settings(), "build_agent", "single")
    reset = veupathdb_auth_token_ctx.set(require_wdk_creds)
    yield
    veupathdb_auth_token_ctx.reset(reset)
    get_settings.cache_clear()


async def _rows_shown(conversation_id: UUID) -> list[FollowUpRows]:
    async with async_session_factory() as session:
        chunks = await session.scalars(
            select(ConversationEvent.chunk).where(
                ConversationEvent.conversation_id == conversation_id
            )
        )
        return [
            FollowUpRows.model_validate(chunk["data"])
            for chunk in chunks
            if chunk["type"] == FOLLOW_UPS_PART
        ]


def _run_args(prompt: str, run_dir: Path) -> RunArgs:
    return parse_run_args(
        [
            prompt,
            "--site",
            _SITE,
            "--mode",
            "build",
            "--approve",
            "auto",
            "--quiet",
            "--run-dir",
            str(run_dir),
            "--wdk-token-env",
            _TOKEN_VARIABLE,
            "--model-all",
            _LUNA,
        ]
    )


def _finish_is_last(rows: FollowUpRows) -> bool:
    kinds = [row.kind for row in rows.rows]
    return "finish" not in kinds[:-1]


def _counted_by_code(rows: FollowUpRows) -> bool:
    return all(
        row.kind == "add_step"
        and row.search_name is not None
        and row.operator is not None
        for row in rows.rows
        if row.count is not None
    )


async def _search_ids(ast: StrategyAst) -> set[str]:
    named: set[str] = set()
    for node in walk(ast.root):
        if node.infer_kind() == "combine":
            continue
        match await search_sheet(_SITE, node.search_name, {}):
            case SearchSheet(display_name=shown) if shown != node.search_name:
                named.add(node.search_name)
            case SearchSheet():
                pass
            case unread:
                pytest.fail(f"{node.search_name} has no sheet: {unread}")
    return named


@pytest.mark.usefixtures("patch_app_db_engine", "db_cleaner", "single_agent_deployment")
async def test_a_single_agent_build_counts_what_the_search_counts(
    tmp_path: Path,
) -> None:
    args = _run_args(_PROMPT, tmp_path)

    capture, _gate = await drive_run(args)
    async with async_session_factory() as session:
        held = await ConversationRepository(session).get_strategy(args.conversation_id)
    ast = StrategyAst.model_validate(held.strategy_ast)
    assert ast.root.infer_kind() == "search", f"the root is a {ast.root.infer_kind()}"
    counted = await search_count(
        _SITE,
        VariantSpec(
            label="root",
            search_name=ast.root.search_name,
            parameters=ast.root.parameters,
            record_type=ast.record_type,
        ),
    )
    shown = (await _rows_shown(args.conversation_id))[-1]

    assert capture.has_error is False
    assert root_count(ast) == counted.gene_count
    assert (2 <= len(shown.rows) <= 4, _finish_is_last(shown)) == (True, True)


@pytest.mark.usefixtures("patch_app_db_engine", "db_cleaner", "single_agent_deployment")
async def test_a_broad_goal_shows_rows_in_the_sites_words(tmp_path: Path) -> None:
    args = _run_args(_BROAD_PROMPT, tmp_path)

    capture, _gate = await drive_run(args)
    async with async_session_factory() as session:
        held = await ConversationRepository(session).get_strategy(args.conversation_id)
    ids = await _search_ids(StrategyAst.model_validate(held.strategy_ast))
    shown = (await _rows_shown(args.conversation_id))[-1]
    raw = [(row.label, name) for row in shown.rows for name in ids if name in row.label]

    assert capture.has_error is False
    assert (2 <= len(shown.rows) <= 4, _finish_is_last(shown)) == (True, True)
    assert _counted_by_code(shown) is True
    assert raw == []
