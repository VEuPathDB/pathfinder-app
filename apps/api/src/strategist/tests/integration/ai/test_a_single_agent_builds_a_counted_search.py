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
from veupathdb.domain.strategy import StrategyAst

from strategist.devtools.chat import drive_run, parse_run_args
from strategist.domain.follow_ups import FOLLOW_UPS_PART, FollowUpRows
from strategist.persistence.repositories.conversation import ConversationRepository
from strategist.platform.config import get_settings
from strategist.services.experiment.search_reads import search_count
from strategist.services.experiment.variant_comparison import VariantSpec
from strategist.tests._support.decisions import OFFLINE_OPENAI_KEY

pytestmark = [pytest.mark.live_wdk, pytest.mark.live_model]

_SITE = "plasmodb"
_PROMPT = "Find Plasmodium falciparum 3D7 genes with a predicted signal peptide"
_TOKEN_VARIABLE = "STRATEGIST_LIVE_WDK_TOKEN"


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


@pytest.mark.usefixtures("patch_app_db_engine", "db_cleaner", "single_agent_deployment")
async def test_a_single_agent_build_counts_what_the_search_counts(
    tmp_path: Path,
) -> None:
    args = parse_run_args(
        [
            _PROMPT,
            "--site",
            _SITE,
            "--mode",
            "build",
            "--approve",
            "auto",
            "--quiet",
            "--run-dir",
            str(tmp_path),
            "--wdk-token-env",
            _TOKEN_VARIABLE,
        ]
    )

    capture, _gate = await drive_run(args)
    async with async_session_factory() as session:
        held = await ConversationRepository(session).get_strategy(args.conversation_id)
    ast = StrategyAst.model_validate(held.strategy_ast)
    counted = await search_count(
        _SITE,
        VariantSpec(
            label="root",
            search_name=ast.root.search_name,
            parameters=ast.root.parameters,
            record_type=ast.record_type,
        ),
    )
    rows = await _rows_shown(args.conversation_id)

    assert capture.has_error is False
    assert held.estimated_size == counted.gene_count
    assert [row.kind for row in rows[-1].rows if row.kind == "finish"] == ["finish"]
