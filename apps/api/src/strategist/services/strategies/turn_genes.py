from __future__ import annotations

from uuid import UUID

from assistant_core.platform.db import DBSessionFactory, async_session_factory
from assistant_core.platform.logging import get_logger
from veupathdb.domain.strategy import StrategyAst
from veupathdb.errors import VEuPathDBError

from strategist.domain.root_genes import (
    NO_GENES,
    STEP_IDS_CAP,
    GeneMoves,
    RootGenes,
    gene_moves,
    listed_genes,
)
from strategist.domain.strategy.revision import parse_strategy_ast
from strategist.domain.unread import Unread
from strategist.persistence.models import StrategyRevisionView
from strategist.persistence.repositories.strategy_revision import (
    THE_TURNS_WRITES,
    StrategyRevisionRepository,
)
from strategist.services.gene_sets.step_genes import first_step_gene_ids

logger = get_logger(__name__)


async def _read_genes(site_id: str, ast: StrategyAst) -> RootGenes | Unread:
    wdk_root = (ast.wdk_step_ids or {}).get(ast.root.id)
    if wdk_root is None:
        return Unread(reason="the strategy's root is not on the site")
    count = (ast.step_counts or {}).get(ast.root.id)
    if count is not None and count > STEP_IDS_CAP:
        return RootGenes(total=count)
    try:
        listed = await first_step_gene_ids(site_id, wdk_root, limit=STEP_IDS_CAP)
    except VEuPathDBError as exc:
        logger.warning("The root's genes were not read", error=str(exc))
        return Unread(reason=exc.title)
    return listed_genes(listed.total, listed.gene_ids)


async def kept_genes(
    revisions: StrategyRevisionRepository,
    site_id: str,
    revision: StrategyRevisionView,
) -> RootGenes | Unread:
    if revision.root_genes is not None:
        return revision.root_genes
    match parse_strategy_ast(revision.strategy_ast):
        case StrategyAst() as ast:
            genes = await _read_genes(site_id, ast)
        case None:
            genes = NO_GENES
        case Unread() as unread:
            return unread
    match genes:
        case RootGenes():
            await revisions.keep_root_genes(revision.id, genes)
        case Unread():
            pass
    return genes


async def genes_of_the_strategy(
    db_session_factory: DBSessionFactory,
    *,
    conversation_id: UUID,
    site_id: str,
    revision: str,
) -> RootGenes | Unread:
    async with db_session_factory() as session:
        revisions = StrategyRevisionRepository(session)
        latest = await revisions.latest(conversation_id)
        if latest is None or latest.revision != revision:
            return Unread(reason="the thread holds no record of its current revision")
        genes = await kept_genes(revisions, site_id, latest)
        await session.commit()
        return genes


def _held_genes(revision: StrategyRevisionView | None) -> RootGenes | None:
    if revision is None or parse_strategy_ast(revision.strategy_ast) is None:
        return NO_GENES
    return revision.root_genes


async def keep_the_genes_before_the_turn(site_id: str) -> None:
    turn = THE_TURNS_WRITES.get()
    if turn is None or turn.site_written:
        return
    turn.site_written = True
    async with async_session_factory() as session:
        revisions = StrategyRevisionRepository(session)
        before = await revisions.before_the_turn(
            turn.conversation_id, message_id=turn.message_id
        )
        if before is None or before.root_genes is not None:
            return
        await kept_genes(revisions, site_id, before)
        await session.commit()


async def _genes_before(
    revisions: StrategyRevisionRepository,
    site_id: str,
    before: StrategyRevisionView | None,
) -> RootGenes | Unread | None:
    held = _held_genes(before)
    turn = THE_TURNS_WRITES.get()
    if held is not None or before is None or turn is None or turn.site_written:
        return held
    return await kept_genes(revisions, site_id, before)


async def moved_genes(
    revisions: StrategyRevisionRepository,
    site_id: str,
    *,
    before: StrategyRevisionView | None,
    last: StrategyRevisionView,
) -> tuple[GeneMoves, GeneMoves] | None:
    was = await _genes_before(revisions, site_id, before)
    now = await kept_genes(revisions, site_id, last)
    match was, now:
        case RootGenes(), RootGenes():
            return gene_moves(was, now)
        case _:
            return None


__all__ = [
    "genes_of_the_strategy",
    "keep_the_genes_before_the_turn",
    "kept_genes",
    "moved_genes",
]
