from __future__ import annotations

from uuid import UUID

from assistant_core.platform.db import DBSessionFactory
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
    THE_TURNS_MESSAGE,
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


def _held_genes(revision: StrategyRevisionView | None) -> RootGenes | None:
    if revision is None or parse_strategy_ast(revision.strategy_ast) is None:
        return NO_GENES
    return revision.root_genes


async def keep_the_genes_before_the_turn(
    site_id: str,
    conversation_id: UUID | None,
    session_factory: DBSessionFactory | None,
) -> None:
    turn = THE_TURNS_MESSAGE.get()
    if turn is None or conversation_id is None or session_factory is None:
        return
    async with session_factory() as session:
        revisions = StrategyRevisionRepository(session)
        before = await revisions.before_the_turn(conversation_id, message_id=turn)
        if before is None or before.root_genes is not None:
            return
        await kept_genes(revisions, site_id, before)
        await session.commit()


async def moved_genes(
    revisions: StrategyRevisionRepository,
    site_id: str,
    *,
    before: StrategyRevisionView | None,
    last: StrategyRevisionView,
) -> tuple[GeneMoves, GeneMoves] | None:
    was = _held_genes(before)
    now = await kept_genes(revisions, site_id, last)
    match was, now:
        case RootGenes(), RootGenes():
            return gene_moves(was, now)
        case _:
            return None


__all__ = ["keep_the_genes_before_the_turn", "kept_genes", "moved_genes"]
