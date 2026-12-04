from __future__ import annotations

import pytest
from pydantic_ai import RunContext
from pydantic_ai.exceptions import ModelRetry
from veupathdb.domain.parameters import StringValue
from veupathdb.domain.strategy import CombineOp, StrategyStepNode, flatten_tree

from strategist.ai.lead.sub_agent_tools import LeadDeps
from strategist.ai.single import rows
from strategist.ai.single.rows import FollowUpRowIn, suggest_next_steps
from strategist.domain.follow_ups import FOLLOW_UPS_PART, FollowUpRow, FollowUpRows
from strategist.domain.strategy.revision import step_revision
from strategist.domain.strategy.session import StrategyGraph, StrategySession
from strategist.services.strategies import slow_searches
from strategist.tests._support.explore_turns import chunks_of
from strategist.tests._support.run_context import lead_run_context

_KEEP = FollowUpRowIn(
    label="Keep those expressed in blood stages",
    kind="add_step",
    search_name="GenesByRNASeqEvidence",
    parameters={"stage": ["blood"]},
    operator=CombineOp.INTERSECT,
    count=410,
)
_REMOVE = FollowUpRowIn(
    label="Remove those with a human ortholog",
    kind="add_step",
    search_name="GenesByOrthologPattern",
    operator=CombineOp.MINUS,
    count=380,
)


@pytest.fixture
def written(monkeypatch: pytest.MonkeyPatch) -> list[object]:
    payloads: list[object] = []
    monkeypatch.setattr(rows, "get_stream_writer", lambda: payloads.append)
    return payloads


def _context() -> RunContext[LeadDeps]:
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
    return lead_run_context(strategy_session=session)


def _stored(ctx: RunContext[LeadDeps]) -> FollowUpRows:
    return ctx.deps.state.domain.follow_ups


async def test_the_rows_are_numbered_and_the_finish_row_comes_last(
    written: list[object],
) -> None:
    ctx = _context()
    await suggest_next_steps(ctx, [_KEEP, _REMOVE], offer_finish=True)
    stored = _stored(ctx)
    assert [(r.id, r.kind, r.label, r.count) for r in stored.rows] == [
        ("r1", "add_step", "Keep those expressed in blood stages", 410),
        ("r2", "add_step", "Remove those with a human ortholog", 380),
        ("r3", "finish", "Finish the rest with your best guesses", None),
    ]


async def test_one_follow_ups_part_carries_the_stored_rows(
    written: list[object],
) -> None:
    ctx = _context()
    await suggest_next_steps(ctx, [_KEEP], offer_finish=False)
    chunks = chunks_of(written)
    assert [c["type"] for c in chunks] == [FOLLOW_UPS_PART]
    assert FollowUpRows.model_validate(chunks[0]["data"]) == _stored(ctx)


async def test_new_rows_replace_the_open_ones_and_take_new_ids(
    written: list[object],
) -> None:
    ctx = _context()
    await suggest_next_steps(ctx, [_KEEP, _REMOVE], offer_finish=False)
    await suggest_next_steps(ctx, [_REMOVE], offer_finish=True)
    stored = _stored(ctx)
    assert [r.id for r in stored.rows] == ["r3", "r4"]
    assert stored.open("r1") is None
    assert len(chunks_of(written)) == 2


async def test_a_change_row_holds_the_revision_of_its_step(
    written: list[object],
) -> None:
    ctx = _context()
    change = FollowUpRowIn(
        label="Use P. vivax P01 instead",
        kind="change_value",
        target_step_id="step_a",
        parameters={"organism": ["Plasmodium vivax P01"]},
    )
    await suggest_next_steps(ctx, [change], offer_finish=False)
    graph = ctx.deps.runtime.strategy_session.get_graph(None)
    assert graph is not None
    (row,) = _stored(ctx).rows
    assert row.target_revision == step_revision(graph.steps, "step_a")
    assert row.target_revision != ""


async def test_a_change_row_on_a_step_the_strategy_lacks_is_retried(
    written: list[object],
) -> None:
    ctx = _context()
    remove = FollowUpRowIn(
        label="Remove the expression step",
        kind="remove_step",
        target_step_id="step_z",
    )
    with pytest.raises(ModelRetry, match="step_z is not a step"):
        await suggest_next_steps(ctx, [remove], offer_finish=False)
    assert (_stored(ctx), written) == (FollowUpRows(), [])


async def test_a_label_that_contradicts_its_operator_is_retried(
    written: list[object],
) -> None:
    ctx = _context()
    wrong = _KEEP.model_copy(update={"label": "Add those expressed in blood"})
    with pytest.raises(ModelRetry, match="starts with 'Keep those '"):
        await suggest_next_steps(ctx, [wrong], offer_finish=False)
    assert written == []


async def test_a_slow_search_shows_no_count(
    written: list[object], monkeypatch: pytest.MonkeyPatch
) -> None:
    del written
    monkeypatch.setitem(
        slow_searches._SLOW_SEARCHES, ("plasmodb", "GenesByOrthologPattern"), True
    )
    snp = FollowUpRowIn(
        label="Keep those with a coding SNP",
        kind="add_step",
        search_name="GenesByNgsSnps",
        operator=CombineOp.INTERSECT,
        count=12,
    )
    ctx = _context()
    await suggest_next_steps(ctx, [_KEEP, _REMOVE, snp], offer_finish=False)
    assert [r.count for r in _stored(ctx).rows] == [410, None, None]


async def test_the_answer_names_each_stored_row(written: list[object]) -> None:
    del written
    answer = await suggest_next_steps(_context(), [_KEEP], offer_finish=True)
    assert answer == (
        "Stored rows: r1: Keep those expressed in blood stages; "
        "r2: Finish the rest with your best guesses"
    )


def test_a_stored_row_holds_every_value_the_model_stated() -> None:
    assert set(FollowUpRowIn.model_fields) == set(FollowUpRow.model_fields) - {
        "id",
        "target_revision",
    }
