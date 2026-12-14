from __future__ import annotations

from dataclasses import replace

import pytest
from pydantic import ValidationError
from pydantic_ai import RunContext
from pydantic_ai.exceptions import ModelRetry
from veupathdb.domain.parameters import (
    MultiPickValue,
    ParamValue,
    StringValue,
)
from veupathdb.domain.strategy import CombineOp, StrategyStepNode, flatten_tree

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.single import rows
from strategist.ai.single.rows import FollowUpRowIn, suggest_next_steps
from strategist.domain.follow_ups import FOLLOW_UPS_PART, FollowUpRow, FollowUpRows
from strategist.domain.strategy.revision import step_revision
from strategist.domain.strategy.session import StrategyGraph, StrategySession
from strategist.tests._support.explore_turns import chunks_of
from strategist.tests._support.run_context import lead_run_context
from strategist.tests.unit.ai._row_catalog import RowCatalog, install_row_catalog
from strategist.tests.unit.ai.tools.conftest import summary_chunks

_KEEP = FollowUpRowIn(
    label="Keep those expressed in blood stages",
    kind="add_step",
    search_name="GenesByRNASeqEvidence",
    parameters={"stage": ["blood"]},
    operator=CombineOp.INTERSECT,
)
_CHANGE = FollowUpRowIn(
    label="Set Organism to Plasmodium vivax P01 in Organism",
    kind="change_value",
    target_step_id="step_a",
    parameters={"organism": ["Plasmodium vivax P01"]},
)
_REMOVE = FollowUpRowIn(
    label="Remove those with a human ortholog",
    kind="add_step",
    search_name="GenesByOrthologPattern",
    operator=CombineOp.MINUS,
)


@pytest.fixture
def written(monkeypatch: pytest.MonkeyPatch) -> list[object]:
    payloads: list[object] = []
    monkeypatch.setattr(rows, "get_stream_writer", lambda: payloads.append)
    return payloads


@pytest.fixture(autouse=True)
def catalog(monkeypatch: pytest.MonkeyPatch) -> RowCatalog:
    return install_row_catalog(monkeypatch)


_VIVAX = MultiPickValue(values=["Plasmodium vivax P01"])


def _context(**held: ParamValue) -> RunContext[LeadDeps]:
    session = StrategySession(site_id="plasmodb")
    graph = StrategyGraph(graph_id="g1", name="g", site_id="plasmodb")
    graph.record_type = "transcript"
    graph.steps.update(
        flatten_tree(
            StrategyStepNode(
                id="step_a",
                search_name="GenesByTaxon",
                display_name="Organism",
                parameters={"organism": StringValue(value="Pf3D7"), **held},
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
    await suggest_next_steps(
        ctx, [_KEEP, _REMOVE], ["Why these genes?"], offer_finish=True
    )
    stored = _stored(ctx)
    assert [(r.id, r.kind, r.label, r.count) for r in stored.rows] == [
        ("r1", "add_step", "Keep those expressed in blood stages", None),
        ("r2", "add_step", "Remove those with a human ortholog", None),
        ("r3", "finish", "Finish the rest with your best guesses", None),
        ("r4", "ask", "Why these genes?", None),
    ]


async def test_one_follow_ups_part_carries_the_stored_rows(
    written: list[object],
) -> None:
    ctx = _context()
    await suggest_next_steps(ctx, [_KEEP], ["Why these genes?"], offer_finish=False)
    chunks = chunks_of(written)
    assert [c["type"] for c in chunks] == [FOLLOW_UPS_PART]
    assert FollowUpRows.model_validate(chunks[0]["data"]) == _stored(ctx)


async def test_new_rows_replace_the_open_ones_and_take_new_ids(
    written: list[object],
) -> None:
    ctx = _context()
    await suggest_next_steps(
        ctx, [_KEEP, _REMOVE], ["Why these genes?"], offer_finish=False
    )
    await suggest_next_steps(ctx, [_REMOVE], ["Why these genes?"], offer_finish=True)
    stored = _stored(ctx)
    assert [r.id for r in stored.rows] == ["r4", "r5", "r6"]
    assert stored.open("r1") is None
    assert len(chunks_of(written)) == 2


async def test_a_change_row_holds_the_revision_of_its_step(
    written: list[object],
) -> None:
    ctx = _context()
    await suggest_next_steps(ctx, [_CHANGE], ["Why these genes?"], offer_finish=False)
    graph = ctx.deps.runtime.strategy_session.get_graph(None)
    assert graph is not None
    row, _ = _stored(ctx).rows
    assert (row.target_revision, row.action_words) == (
        step_revision(graph.steps, "step_a"),
        "Set Organism to Plasmodium vivax P01 on Organism",
    )
    assert row.target_revision != ""


def test_a_stated_row_cannot_send_the_researcher_elsewhere() -> None:
    with pytest.raises(ValidationError, match="kind"):
        FollowUpRowIn.model_validate(
            {"label": "Open a new conversation on VEuPathDB", "kind": "other"}
        )


async def test_a_change_row_keeps_the_name_its_step_takes(
    written: list[object],
) -> None:
    del written
    ctx = _context()
    renamed = _CHANGE.model_copy(update={"step_name": "P. vivax genes"})
    await suggest_next_steps(ctx, [renamed], ["Why these genes?"], offer_finish=False)
    assert [row.step_name for row in _stored(ctx).rows] == ["P. vivax genes", None]


async def test_a_replace_row_keeps_its_label_and_words_its_exact_action(
    written: list[object],
) -> None:
    del written
    ctx = _context()
    berghei = FollowUpRowIn(
        label="Use the rodent model instead",
        kind="replace_step",
        search_name="GenesByTaxon",
        parameters={"organism": ["Plasmodium berghei ANKA"]},
        target_step_id="step_a",
    )
    await suggest_next_steps(ctx, [berghei], ["Why these genes?"], offer_finish=False)
    assert [(row.label, row.action_words) for row in _stored(ctx).rows] == [
        (
            "Use the rodent model instead",
            "Replace Organism with Organism (Organism: Plasmodium berghei ANKA)",
        ),
        ("Why these genes?", None),
    ]


_FALCIPARUM_STRAINS = [
    f"Plasmodium falciparum {strain}"
    for strain in ("3D7", "7G8", "Dd2", "HB3", "IT", "NF54", "GB4", "KH01")
]


async def test_a_replace_opening_names_the_species_it_states_not_its_strains(
    written: list[object], catalog: RowCatalog
) -> None:
    del written
    catalog.leaves["Plasmodium falciparum"] = _FALCIPARUM_STRAINS
    ctx = _context()
    opening = "Replace Organism with Organism (Organism: Plasmodium falciparum)"
    species = FollowUpRowIn(
        label=f"{opening}, every strain",
        kind="replace_step",
        search_name="GenesByTaxon",
        parameters={"organism": ["Plasmodium falciparum"]},
        target_step_id="step_a",
    )

    await suggest_next_steps(ctx, [species], ["Why these genes?"], offer_finish=False)

    assert [row.action_words for row in _stored(ctx).rows] == [opening, None]


async def test_every_row_s_values_are_read_by_the_site_s_rules(
    written: list[object], catalog: RowCatalog
) -> None:
    del written
    ctx = _context()
    await suggest_next_steps(
        ctx, [_KEEP, _CHANGE], ["Why these genes?"], offer_finish=True
    )
    assert catalog.reads == [
        ("GenesByRNASeqEvidence", {"stage": ["blood"]}),
        ("GenesByTaxon", {"organism": ["Plasmodium vivax P01"]}),
    ]


async def test_an_unmeasured_row_with_a_value_the_site_refuses_is_retried(
    written: list[object], catalog: RowCatalog
) -> None:
    catalog.refused.add("GenesByOrthologPattern")
    ctx = _context()
    with pytest.raises(ModelRetry, match="GenesByOrthologPattern: the site holds no"):
        await suggest_next_steps(
            ctx, [_KEEP, _REMOVE], ["Why these genes?"], offer_finish=False
        )
    assert (_stored(ctx), written) == (FollowUpRows(), [])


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
        await suggest_next_steps(
            ctx, [remove], ["Why these genes?"], offer_finish=False
        )
    assert (_stored(ctx), written) == (FollowUpRows(), [])


async def test_a_natural_add_step_label_stores_without_prefix_retry(
    written: list[object],
) -> None:
    ctx = _context()
    natural = _KEEP.model_copy(
        update={"label": "Restrict to the very-low-variation subset (2 genes)"}
    )

    await suggest_next_steps(ctx, [natural], ["Why these genes?"], offer_finish=False)

    assert len(_stored(ctx).rows) == 2
    assert _stored(ctx).rows[0].label == (
        "Restrict to the very-low-variation subset (2 genes)"
    )
    assert len(written) == 1


async def test_the_answer_names_each_stored_row(written: list[object]) -> None:
    del written
    answer = await suggest_next_steps(
        replace(_context(), tool_call_id="call_1"),
        [_KEEP],
        ["Why these genes?"],
        offer_finish=True,
    )
    [summary] = summary_chunks(list(answer.metadata or []))
    assert (summary.data["action"], summary.data["result"]) == (
        "Offered next steps",
        "3 next steps",
    )
    assert answer.return_value == (
        "Stored rows: r1: Keep those expressed in blood stages; "
        "r2: Finish the rest with your best guesses; r3: Why these genes?"
    )


def test_a_stored_row_holds_every_value_the_model_stated_and_no_count() -> None:
    assert set(FollowUpRowIn.model_fields) == set(FollowUpRow.model_fields) - {
        "id",
        "target_revision",
        "action_words",
        "count",
        "reading",
    }


async def test_a_change_row_labels_its_values_under_the_values_its_step_will_hold(
    written: list[object], catalog: RowCatalog
) -> None:
    del written
    held = StringValue(value="kept")
    ctx = _context(stage=held)
    await suggest_next_steps(ctx, [_CHANGE], ["Why these genes?"], offer_finish=False)
    assert catalog.sheets == [
        ("GenesByTaxon", {"organism": _VIVAX, "stage": held}, "transcript")
    ]


async def test_a_stated_value_the_site_reads_nothing_for_is_retried(
    written: list[object], catalog: RowCatalog
) -> None:
    catalog.dropped.add("organism")
    ctx = _context()
    with pytest.raises(
        ModelRetry, match="The site read no value for organism on GenesByTaxon"
    ):
        await suggest_next_steps(
            ctx, [_CHANGE], ["Why these genes?"], offer_finish=False
        )
    assert (_stored(ctx), written) == (FollowUpRows(), [])


async def test_with_no_strategy_a_change_row_is_refused(
    written: list[object],
) -> None:
    ctx = lead_run_context()

    with pytest.raises(ModelRetry, match="questions only"):
        await suggest_next_steps(ctx, [_KEEP], ["Why these genes?"], offer_finish=False)
    assert (_stored(ctx), written) == (FollowUpRows(), [])


async def test_with_no_strategy_the_questions_are_stored_as_question_rows(
    written: list[object],
) -> None:
    ctx = lead_run_context()

    await suggest_next_steps(ctx, [], ["Why these genes?"], offer_finish=False)

    assert [(r.id, r.kind, r.label) for r in _stored(ctx).rows] == [
        ("r1", "ask", "Why these genes?")
    ]
    assert ctx.deps.state.turn_markers.rows_offered is True


async def test_suggest_next_steps_allows_changes_with_no_questions(
    written: list[object],
) -> None:
    ctx = _context()

    await suggest_next_steps(ctx, [_KEEP], None, offer_finish=False)

    assert [(r.id, r.kind, r.label) for r in _stored(ctx).rows] == [
        ("r1", "add_step", _KEEP.label)
    ]
    assert ctx.deps.state.turn_markers.rows_offered is True
    assert len(written) == 1


async def test_rows_past_four_are_sent_back_naming_the_bound(
    written: list[object],
) -> None:
    ctx = _context()

    with pytest.raises(ModelRetry, match="at most 4 rows"):
        await suggest_next_steps(
            ctx, [_KEEP, _REMOVE], ["Why?", "How do they compare?"], offer_finish=True
        )
    assert (_stored(ctx), written) == (FollowUpRows(), [])
