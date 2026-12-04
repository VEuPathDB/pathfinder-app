from __future__ import annotations

import re
from typing import Literal

import pytest
from pydantic import JsonValue
from pydantic_ai import RunContext
from pydantic_ai.exceptions import ModelRetry
from veupathdb.domain.parameters import (
    MultiPickValue,
    ParamValue,
    SinglePickValue,
    StringValue,
)
from veupathdb.domain.strategy import CombineOp, StrategyStepNode, flatten_tree

from strategist.ai.lead.sub_agent_tools import LeadDeps
from strategist.ai.single import rows
from strategist.ai.single.rows import FollowUpRowIn, suggest_next_steps
from strategist.domain.follow_ups import FOLLOW_UPS_PART, FollowUpRow, FollowUpRows
from strategist.domain.strategy.revision import step_revision
from strategist.domain.strategy.session import StrategyGraph, StrategySession
from strategist.tests._support.explore_turns import chunks_of
from strategist.tests._support.run_context import lead_run_context
from strategist.tests.unit.ai._row_catalog import RowCatalog, install_row_catalog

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


_PERCENTILE = "GenesByRNASeqpfal3D7_Gomez-Diaz_asexual_stages_ebi_rnaSeq_RSRCPercentile"
_PERCENTILE_NAME = (
    "P. falciparum 3D7 Asexual blood stages, salivary gland sporozoite and "
    "midgut oocyst transcriptomes RNA-Seq (percentile): all"
)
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
    await suggest_next_steps(ctx, [_KEEP, _REMOVE], offer_finish=True)
    stored = _stored(ctx)
    assert [(r.id, r.kind, r.label, r.count) for r in stored.rows] == [
        ("r1", "add_step", "Keep those expressed in blood stages", None),
        ("r2", "add_step", "Remove those with a human ortholog", None),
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
    await suggest_next_steps(ctx, [_CHANGE], offer_finish=False)
    graph = ctx.deps.runtime.strategy_session.get_graph(None)
    assert graph is not None
    (row,) = _stored(ctx).rows
    assert (row.target_revision, row.action_words) == (
        step_revision(graph.steps, "step_a"),
        "Set Organism to Plasmodium vivax P01 in Organism",
    )
    assert row.target_revision != ""


async def test_a_replace_label_must_name_the_search_and_values_it_writes(
    written: list[object],
) -> None:
    ctx = _context()
    berghei = FollowUpRowIn(
        label="Replace Organism with P. vivax genes",
        kind="replace_step",
        search_name="GenesByTaxon",
        parameters={"organism": ["Plasmodium berghei ANKA"]},
        target_step_id="step_a",
    )
    opening = "Replace Organism with Organism (Organism: Plasmodium berghei ANKA)"
    with pytest.raises(ModelRetry, match=re.escape(f"starts with {opening!r}")):
        await suggest_next_steps(ctx, [berghei], offer_finish=False)
    said = berghei.model_copy(update={"label": f"{opening}, the rodent model"})
    await suggest_next_steps(ctx, [said], offer_finish=False)
    assert [row.action_words for row in _stored(ctx).rows] == [opening]


async def test_every_row_s_values_are_read_by_the_site_s_rules(
    written: list[object], catalog: RowCatalog
) -> None:
    del written
    ctx = _context()
    await suggest_next_steps(ctx, [_KEEP, _REMOVE, _CHANGE], offer_finish=True)
    assert catalog.reads == [
        ("GenesByRNASeqEvidence", {"stage": ["blood"]}),
        ("GenesByOrthologPattern", {}),
        ("GenesByTaxon", {"organism": ["Plasmodium vivax P01"]}),
    ]


async def test_an_unmeasured_row_with_a_value_the_site_refuses_is_retried(
    written: list[object], catalog: RowCatalog
) -> None:
    catalog.refused.add("GenesByOrthologPattern")
    ctx = _context()
    with pytest.raises(ModelRetry, match="GenesByOrthologPattern: the site holds no"):
        await suggest_next_steps(ctx, [_KEEP, _REMOVE], offer_finish=False)
    assert (_stored(ctx), written) == (FollowUpRows(), [])


@pytest.mark.parametrize(
    "stated",
    [
        FollowUpRowIn(
            label="Set Organism to Plasmodium vivax P01 in Organism",
            kind="remove_step",
            target_step_id="step_a",
        ),
        FollowUpRowIn(
            label="Drop Organism",
            kind="change_value",
            target_step_id="step_a",
            parameters={"organism": ["Plasmodium vivax P01"]},
        ),
        FollowUpRowIn(
            label="Replace Organism with Organism (Organism: Plasmodium vivax P01)",
            kind="replace_step",
            search_name="GenesByTaxon",
            parameters={"organism": ["Plasmodium berghei ANKA"]},
            target_step_id="step_a",
        ),
    ],
)
async def test_a_change_label_that_says_another_action_is_retried(
    written: list[object], stated: FollowUpRowIn
) -> None:
    ctx = _context()
    with pytest.raises(ModelRetry, match=f"this {stated.kind} row starts with"):
        await suggest_next_steps(ctx, [stated], offer_finish=False)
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


async def test_the_answer_names_each_stored_row(written: list[object]) -> None:
    del written
    answer = await suggest_next_steps(_context(), [_KEEP], offer_finish=True)
    assert answer == (
        "Stored rows: r1: Keep those expressed in blood stages; "
        "r2: Finish the rest with your best guesses"
    )


def test_a_stored_row_holds_every_value_the_model_stated_and_no_count() -> None:
    assert set(FollowUpRowIn.model_fields) == set(FollowUpRow.model_fields) - {
        "id",
        "target_revision",
        "action_words",
        "count",
        "display_name",
    }


async def test_the_step_a_row_writes_is_named_from_its_search_and_values(
    written: list[object],
) -> None:
    del written
    ctx = _context()
    keep = FollowUpRowIn(
        label="Keep those of every gene type",
        kind="add_step",
        search_name=_PERCENTILE,
        parameters={"protein_coding_only": "no"},
        operator=CombineOp.INTERSECT,
    )
    await suggest_next_steps(ctx, [keep], offer_finish=False)
    assert [row.display_name for row in _stored(ctx).rows] == [_PERCENTILE_NAME]


async def test_a_change_row_labels_its_values_under_the_values_its_step_will_hold(
    written: list[object], catalog: RowCatalog
) -> None:
    del written
    held = StringValue(value="kept")
    ctx = _context(stage=held)
    await suggest_next_steps(ctx, [_CHANGE], offer_finish=False)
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
        await suggest_next_steps(ctx, [_CHANGE], offer_finish=False)
    assert (_stored(ctx), written) == (FollowUpRows(), [])


@pytest.mark.parametrize(
    ("kind", "words", "parameters"),
    [
        (
            "change_value",
            f"Set Minimum expression percentile to 90 in {_PERCENTILE_NAME}",
            {"min_expression_percentile": "90"},
        ),
        ("remove_step", f"Drop {_PERCENTILE_NAME}", {}),
    ],
)
async def test_a_change_row_names_an_unnamed_step_by_its_search(
    written: list[object],
    kind: Literal["change_value", "remove_step"],
    words: str,
    parameters: dict[str, JsonValue],
) -> None:
    del written
    session = StrategySession(site_id="plasmodb")
    graph = StrategyGraph(graph_id="g1", name="g", site_id="plasmodb")
    graph.record_type = "transcript"
    graph.steps.update(
        flatten_tree(
            StrategyStepNode(
                id="step_b",
                search_name=_PERCENTILE,
                parameters={"protein_coding_only": SinglePickValue(value="no")},
            )
        )
    )
    graph.recompute_roots()
    session.add_graph(graph)
    ctx = lead_run_context(strategy_session=session)
    stated = FollowUpRowIn(
        label=words, kind=kind, target_step_id="step_b", parameters=parameters
    )
    await suggest_next_steps(ctx, [stated], offer_finish=False)
    assert [row.action_words for row in _stored(ctx).rows] == [words]
