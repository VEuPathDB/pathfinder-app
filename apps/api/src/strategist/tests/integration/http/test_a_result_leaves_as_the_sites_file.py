from __future__ import annotations

import contextlib
import csv
import io
from collections.abc import AsyncGenerator
from dataclasses import dataclass
from uuid import UUID, uuid4

import httpx
import pytest
from assistant_core.persistence.models import Conversation
from assistant_core.platform.db import async_session_factory
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession
from veupathdb.auth_context import veupathdb_auth_token_ctx
from veupathdb.domain.parameters import MultiPickValue, SinglePickValue
from veupathdb.domain.strategy import StrategyStepNode
from veupathdb.errors import VEuPathDBError
from veupathdb.wdk import get_strategy_api
from veupathdb_mcp.records import UnknownNameError

from strategist.persistence.models import (
    ConversationStrategy,
    PersistedStrategyGraph,
)
from strategist.platform.identity import STRATEGIST_ASSISTANT_ID
from strategist.services.export.step_report import export_step_report
from strategist.services.gene_sets.operations import GeneSetService
from strategist.services.gene_sets.store import get_gene_set_store
from strategist.services.strategies.context import StrategyMutationContext
from strategist.services.strategies.session_factory import build_strategy_session
from strategist.services.strategies.tree_build import build_the_tree
from strategist.tests.integration.http.conftest import client_for, make_user
from strategist.tests.integration.strategies.conftest import ORGANISM, text_leaf

pytestmark = [pytest.mark.live_wdk, pytest.mark.asyncio]

_SITE = "plasmodb"
_FEW_GENES = "glucosaminyltransferase"


@dataclass(frozen=True)
class _Built:
    user_id: UUID
    conversation_id: UUID
    wdk_step_id: int
    gene_count: int


@contextlib.asynccontextmanager
async def _built_from(
    db_session: AsyncSession, token: str, root: StrategyStepNode
) -> AsyncGenerator[_Built]:
    reset = veupathdb_auth_token_ctx.set(token)
    user = await make_user(db_session)
    conversation_id = uuid4()
    db_session.add(
        Conversation(
            assistant_id=STRATEGIST_ASSISTANT_ID,
            id=conversation_id,
            user_id=user.id,
            site_id=_SITE,
            name="export",
        )
    )
    await db_session.flush()
    db_session.add(ConversationStrategy(conversation_id=conversation_id))
    await db_session.commit()
    session = build_strategy_session(
        site_id=_SITE,
        strategy_graph=PersistedStrategyGraph(
            id=str(conversation_id),
            name="export",
            strategy_ast=None,
            wdk_strategy_id=None,
        ),
    )
    outcome = await build_the_tree(
        deps=StrategyMutationContext(
            site_id=_SITE,
            strategy_session=session,
            conversation_id=conversation_id,
            db_session_factory=async_session_factory,
        ),
        root=root,
    )
    assert outcome.wdk_strategy_id is not None
    sync = session.sync_state
    assert sync is not None
    step_id = sync.wdk_root_step_id
    assert step_id is not None
    step = await get_strategy_api(_SITE).find_step(step_id)
    assert step.estimated_size is not None
    try:
        yield _Built(user.id, conversation_id, step_id, step.estimated_size)
    finally:
        with contextlib.suppress(VEuPathDBError):
            await get_strategy_api(_SITE).delete_strategy(outcome.wdk_strategy_id)
        veupathdb_auth_token_ctx.reset(reset)


@pytest.fixture
async def built(
    db_session: AsyncSession,
    require_wdk_creds: str,
    patch_app_db_engine: None,
) -> AsyncGenerator[_Built]:
    del patch_app_db_engine
    async with _built_from(
        db_session, require_wdk_creds, text_leaf(_FEW_GENES)
    ) as held:
        yield held


@pytest.fixture
async def secreted(
    db_session: AsyncSession,
    require_wdk_creds: str,
    patch_app_db_engine: None,
) -> AsyncGenerator[_Built]:
    del patch_app_db_engine
    root = StrategyStepNode(
        id="signal",
        search_name="GenesWithSignalPeptide",
        parameters={
            "organism": MultiPickValue(values=[ORGANISM]),
            "signalp_version": SinglePickValue(value="SignalP-6.0"),
        },
    )
    async with _built_from(db_session, require_wdk_creds, root) as held:
        yield held


def _rows(text: str, delimiter: str) -> list[list[str]]:
    return list(csv.reader(io.StringIO(text), delimiter=delimiter))


async def _fetched(url: str) -> httpx.Response:
    async with httpx.AsyncClient(timeout=60) as site:
        return await site.get(url)


async def test_the_result_link_makes_a_fresh_site_csv_each_time(
    app: FastAPI,
    signed_in_to_veupathdb: None,
    require_wdk_creds: str,
    built: _Built,
) -> None:
    del signed_in_to_veupathdb
    path = f"/api/v1/exports/conversations/{built.conversation_id}/result"
    async with client_for(app, built.user_id, wdk_token=require_wdk_creds) as client:
        first = await client.get(path, params={"format": "csv"})
        again = await client.get(path, params={"format": "csv"})

    assert (first.status_code, again.status_code) == (307, 307), first.text
    assert first.headers["location"] != again.headers["location"]
    file = await _fetched(first.headers["location"])
    rows = _rows(file.text, ",")
    assert (file.status_code, file.headers["content-type"]) == (200, "text/csv")
    assert rows[0][0] == "Gene ID"
    assert len(rows) - 1 == built.gene_count


async def test_a_step_link_names_its_step_and_columns(
    app: FastAPI,
    signed_in_to_veupathdb: None,
    require_wdk_creds: str,
    built: _Built,
) -> None:
    del signed_in_to_veupathdb
    async with client_for(app, built.user_id, wdk_token=require_wdk_creds) as client:
        answered = await client.get(
            f"/api/v1/exports/conversations/{built.conversation_id}/result",
            params={
                "format": "tsv",
                "step": built.wdk_step_id,
                "columns": "gene_product",
            },
        )

    assert answered.status_code == 307, answered.text
    rows = _rows((await _fetched(answered.headers["location"])).text, "\t")
    assert rows[0] == ["Gene ID", "Product Description"]


async def test_a_gene_set_link_reports_its_genes_with_columns(
    app: FastAPI,
    signed_in_to_veupathdb: None,
    require_wdk_creds: str,
    built: _Built,
) -> None:
    del signed_in_to_veupathdb
    gene_set = await GeneSetService(get_gene_set_store()).create(
        user_id=built.user_id,
        name="two antigens",
        site_id=_SITE,
        gene_ids=["PF3D7_0102200", "PF3D7_1133400"],
        source="paste",
    )
    async with client_for(app, built.user_id, wdk_token=require_wdk_creds) as client:
        answered = await client.get(
            f"/api/v1/gene-sets/{gene_set.id}/file",
            params={"format": "csv", "columns": "gene_product"},
        )

    assert answered.status_code == 307, answered.text
    rows = _rows((await _fetched(answered.headers["location"])).text, ",")
    assert rows[0] == ["Gene ID", "Product Description"]
    assert sorted(row[0] for row in rows[1:]) == ["PF3D7_0102200", "PF3D7_1133400"]


async def test_a_step_exports_the_columns_asked_as_a_tsv(built: _Built) -> None:
    report = await export_step_report(
        _SITE, built.wdk_step_id, output_format="tsv", columns=["gene_product"]
    )

    rows = _rows((await _fetched(report.url)).text, "\t")
    assert rows[0] == ["Gene ID", "Product Description"]
    assert len(rows) - 1 == built.gene_count == report.record_count


async def test_a_column_the_sites_report_lacks_is_refused(built: _Built) -> None:
    with pytest.raises(UnknownNameError, match="no_such_column"):
        await export_step_report(
            _SITE, built.wdk_step_id, output_format="csv", columns=["no_such_column"]
        )


async def test_a_step_of_genes_with_many_transcripts_exports_one_row_per_gene(
    secreted: _Built,
) -> None:
    report = await export_step_report(_SITE, secreted.wdk_step_id, output_format="csv")

    genes = [row[0] for row in _rows((await _fetched(report.url)).text, ",")[1:]]
    assert len(genes) == len(set(genes)) == secreted.gene_count == report.record_count
