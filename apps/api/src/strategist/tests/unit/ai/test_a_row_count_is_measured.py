from __future__ import annotations

from dataclasses import dataclass, field

import pytest
from cachetools import TTLCache
from pydantic_ai import RunContext
from veupathdb.domain.parameters import StringValue
from veupathdb.domain.strategy import CombineOp, StrategyStepNode, flatten_tree
from veupathdb.wdk import WDKStepTree

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.single import row_counts, rows
from strategist.ai.single.rows import FollowUpRowIn, suggest_next_steps
from strategist.domain.strategy.session import StrategyGraph, StrategySession
from strategist.services.experiment.search_reads import SearchMembership
from strategist.services.experiment.variant_comparison import (
    VariantInput,
    VariantSpec,
)
from strategist.services.gene_sets.step_genes import StepIds
from strategist.services.strategies import slow_searches
from strategist.services.strategies.sync_state import WDKSyncState
from strategist.tests._support.run_context import lead_run_context
from strategist.tests.unit.ai._row_catalog import install_row_catalog

_ROOT_IDS = [f"PF3D7_{n:07d}" for n in range(100)]
_RNA_SEQ = "GenesByRNASeqEvidence"


@dataclass
class _Site:
    listed: StepIds = field(
        default_factory=lambda: StepIds(gene_ids=_ROOT_IDS, total=100)
    )
    search_total: int = 200
    unread: list[str] = field(default_factory=list)
    lists: list[int] = field(default_factory=list)
    asked: list[tuple[str, int]] = field(default_factory=list)


@pytest.fixture
def site(monkeypatch: pytest.MonkeyPatch) -> _Site:
    install_row_catalog(monkeypatch)
    held = _Site()
    monkeypatch.setattr(rows, "get_stream_writer", lambda: lambda _chunk: None)

    async def _lists(site_id: str, wdk_step_id: int, *, listed_at_most: int) -> StepIds:
        del site_id, listed_at_most
        held.lists.append(wdk_step_id)
        return held.listed

    async def _resolved(
        ctx: RunContext[LeadDeps], search: VariantInput, *, record_type: str
    ) -> VariantSpec:
        del ctx
        return VariantSpec(
            label=search.label,
            search_name=search.search_name,
            parameters={},
            record_type=record_type,
        )

    async def _membership(
        site_id: str, spec: VariantSpec, gene_ids: list[str]
    ) -> SearchMembership:
        del site_id
        held.asked.append((spec.search_name, len(gene_ids)))
        return SearchMembership(
            label=spec.label,
            search_name=spec.search_name,
            gene_count=held.search_total,
            held=gene_ids[:30],
            unread=held.unread,
        )

    monkeypatch.setattr(row_counts, "ids_the_step_lists", _lists)
    monkeypatch.setattr(row_counts, "resolved_search", _resolved)
    monkeypatch.setattr(row_counts, "run_search_membership", _membership)
    return held


def _context(*, built: bool = True) -> RunContext[LeadDeps]:
    session = StrategySession(site_id="plasmodb")
    graph = StrategyGraph(graph_id="g1", name="g", site_id="plasmodb")
    graph.record_type = "transcript"
    graph.steps.update(
        flatten_tree(
            StrategyStepNode(
                id="step_a",
                search_name="GenesByTaxon",
                parameters={"organism": StringValue(value="Pf3D7")},
            )
        )
    )
    graph.recompute_roots()
    session.add_graph(graph)
    if built:
        session.sync_state = WDKSyncState(
            wdk_step_ids={"step_a": 100}, wdk_step_tree=WDKStepTree(step_id=100)
        )
    return lead_run_context(strategy_session=session)


def _add(
    operator: CombineOp, search_name: str = "GenesByRNASeqEvidence"
) -> FollowUpRowIn:
    opening = {
        CombineOp.INTERSECT: "Keep those",
        CombineOp.UNION: "Add",
        CombineOp.MINUS: "Remove those",
    }[operator]
    return FollowUpRowIn(
        label=f"{opening} expressed in blood stages",
        kind="add_step",
        search_name=search_name,
        operator=operator,
    )


async def _counts(
    ctx: RunContext[LeadDeps], stated: list[FollowUpRowIn]
) -> list[int | None]:
    await suggest_next_steps(ctx, stated, ["Why these genes?"], offer_finish=False)
    return [row.count for row in ctx.deps.state.domain.follow_ups.rows[: len(stated)]]


async def test_an_add_row_holds_the_count_code_measured_on_the_root(
    site: _Site,
) -> None:
    ctx = _context()
    joined = [_add(CombineOp.INTERSECT), _add(CombineOp.MINUS)]
    assert await _counts(ctx, joined) == [30, 70]
    assert await _counts(ctx, [_add(CombineOp.UNION)]) == [270]
    assert (site.lists, site.asked) == (
        [100, 100],
        [("GenesByRNASeqEvidence", 100)] * 3,
    )


async def test_an_expensive_or_slow_search_shows_no_count(
    site: _Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(
        slow_searches._SLOW_SEARCHES, ("plasmodb", "GenesByOrthologPattern"), True
    )
    stated = [
        _add(CombineOp.INTERSECT, "GenesByNgsSnps"),
        _add(CombineOp.MINUS, "GenesByOrthologPattern"),
    ]
    assert await _counts(_context(), stated) == [None, None]
    assert await _counts(_context(), [_add(CombineOp.INTERSECT)]) == [30]
    assert site.asked == [("GenesByRNASeqEvidence", 100)]


@dataclass(frozen=True)
class _Mark:
    slow_count_seconds: float


@pytest.mark.parametrize(("mark", "slow"), [(0.0, True), (3600.0, False)])
async def test_a_row_read_slower_than_the_mark_marks_its_search(
    site: _Site, monkeypatch: pytest.MonkeyPatch, mark: float, slow: bool
) -> None:
    monkeypatch.setattr(slow_searches, "_SLOW_SEARCHES", TTLCache(maxsize=8, ttl=60))
    monkeypatch.setattr(slow_searches, "get_settings", lambda: _Mark(mark))

    await _counts(_context(), [_add(CombineOp.INTERSECT)])

    assert (site.asked, slow_searches.counts_slowly("plasmodb", _RNA_SEQ)) == (
        [(_RNA_SEQ, 100)],
        slow,
    )


async def test_a_root_read_in_part_shows_no_count(site: _Site) -> None:
    site.listed = StepIds(gene_ids=_ROOT_IDS, total=6000)
    assert await _counts(_context(), [_add(CombineOp.INTERSECT)]) == [None]
    assert (site.lists, site.asked) == ([100], [])


async def test_a_search_read_in_part_shows_no_count(site: _Site) -> None:
    site.unread = ["PF3D7_0000099"]
    assert await _counts(_context(), [_add(CombineOp.UNION)]) == [None]
    assert (site.lists, site.asked) == ([100], [("GenesByRNASeqEvidence", 100)])


@pytest.mark.parametrize(
    ("built", "counts", "lists"), [(True, [30], [100]), (False, [None], [])]
)
async def test_only_a_strategy_with_a_built_root_shows_a_count(
    site: _Site, *, built: bool, counts: list[int | None], lists: list[int]
) -> None:
    assert await _counts(_context(built=built), [_add(CombineOp.INTERSECT)]) == counts
    assert site.lists == lists
