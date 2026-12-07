from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from pydantic import TypeAdapter
from pydantic_ai import ModelRetry, RunContext
from veupathdb.wdk import WDKAnswer
from veupathdb_mcp.catalog import COMPUTE_QUERY, SUBSET_QUERY

from strategist.ai.explore.explore_tools import ProposedCount, propose_readings
from strategist.ai.lead.deps import LeadDeps
from strategist.ai.tools.standalone import _eda_open, _eda_step_cut, eda_step
from strategist.domain.eda_parts import VolcanoCut
from strategist.domain.refusal import Check, Problem, Problems
from strategist.domain.strategy.reading_plan import picked_plan_text
from strategist.platform.refusals import ProblemsRefusal
from strategist.services.eda import analysis_kinds
from strategist.services.experiment import reading_count, variant_comparison
from strategist.services.experiment.reading_count import (
    ProposedReadingDraft,
    drafted,
)
from strategist.tests._support.eda_step_doubles import (
    DE_GENES,
    PHENOTYPE_GENES,
    SAMPLE_ONLY_FACTS,
    de_analysis,
    de_study,
    gene_filter,
    phenotype_subset,
    recording_commit,
    sample_filter,
    wire_analysis,
    wire_gene_count,
)
from strategist.tests._support.eda_subset_search_doubles import (
    PHENOTYPE_SUBSET_SEARCH,
    recorded_eda_definition,
    serve_plasmodb_subset_searches,
)
from strategist.tests._support.explore_turns import RecordedReports, answer_with_ids
from strategist.tests._support.record_classes import list_searches_under
from strategist.tests._support.run_context import lead_run_context
from strategist.tests.unit.ai._single_turns import empty_strategy
from strategist.tests.unit.ai.tools._strategy_edit_stubs import leaf, session_with

_FIXTURES = Path(__file__).resolve().parents[3] / "fixtures" / "wdk"
_PROPOSED: TypeAdapter[list[ProposedCount]] = TypeAdapter(list[ProposedCount])
_UP = VolcanoCut(
    effect_size_threshold=1.0, significance_threshold=0.05, effect_direction="upOnly"
)


def _reports(
    monkeypatch: pytest.MonkeyPatch, search: str, genes: int
) -> RecordedReports:
    meta = {
        "totalCount": genes,
        "displayTotalCount": genes,
        "viewTotalCount": genes,
        "displayViewTotalCount": genes,
        "responseCount": genes,
        "recordClassName": "transcript",
        "attributes": [],
        "tables": [],
        "pagination": {"offset": 0, "numRecords": genes},
    }
    answer = WDKAnswer.model_validate({"meta": meta, "records": []})
    ids = [f"PBANKA_{n:07d}" for n in range(genes)]
    served = RecordedReports(answers={search: answer_with_ids(answer, ids)})
    monkeypatch.setattr(variant_comparison, "get_wdk_client", lambda _site: served)
    monkeypatch.setattr(
        reading_count, "read_search_definition", recorded_eda_definition
    )
    return served


def _draft(**fields: Any) -> ProposedReadingDraft:
    return ProposedReadingDraft.model_validate({"title": "Study genes", **fields})


def _ctx() -> RunContext[LeadDeps]:
    return lead_run_context(site_id="plasmodb", strategy_session=empty_strategy())


async def test_the_subset_count_sends_the_step_create_eda_step_writes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    wire_analysis(monkeypatch, phenotype_subset())
    wire_gene_count(monkeypatch)
    serve_plasmodb_subset_searches(monkeypatch)
    applied: list[Any] = []
    monkeypatch.setattr(
        eda_step, "apply_operations_and_commit", recording_commit(applied)
    )
    served = _reports(monkeypatch, PHENOTYPE_SUBSET_SEARCH, 12)
    ctx = _ctx()

    result = await propose_readings(ctx, [_draft(analysisCut={"label": "berghei"})])
    await eda_step.export_the_analysis(ctx)

    [proposed] = _PROPOSED.validate_python(result.return_value)
    step = applied[0][0].step
    assert served.ran == [
        (step.search_name, {n: v.to_wire() for n, v in step.parameters.items()})
    ]
    assert proposed.plan == "berghei subset"


async def test_a_volcano_cut_is_offered_under_the_comparison_it_keeps(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    wire_analysis(
        monkeypatch, de_analysis(filters=[sample_filter()], with_computation=True)
    )
    wire_gene_count(monkeypatch, study=de_study, genes=DE_GENES)
    _reports(monkeypatch, COMPUTE_QUERY, 12)

    result = await propose_readings(
        _ctx(), [_draft(analysisCut={"label": "up", "volcano": _UP.model_dump()})]
    )

    [proposed] = _PROPOSED.validate_python(result.return_value)
    assert proposed.plan == "Genes higher in normal than in febrile"


async def test_the_picked_plan_places_the_cut_with_create_eda_step(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    wire_analysis(
        monkeypatch, de_analysis(filters=[sample_filter()], with_computation=True)
    )
    wire_gene_count(monkeypatch, study=de_study, genes=DE_GENES)
    ctx = _ctx()
    _reports(monkeypatch, COMPUTE_QUERY, 12)
    await propose_readings(
        ctx, [_draft(analysisCut={"label": "up", "volcano": _UP.model_dump()})]
    )

    [offered] = ctx.deps.state.domain.offered_readings.values()
    text = picked_plan_text(offered, None)

    assert (
        "- up: Genes higher in normal than in febrile, the open study analysis. "
        "Place it with create_eda_step, no placement, and volcano "
        "effect_size_threshold=1.0, significance_threshold=0.05, "
        "effect_direction=upOnly."
    ) in text.splitlines()
    assert "eda_analysis_spec" not in text


async def test_the_picked_plan_places_the_subset_with_no_volcano(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    wire_analysis(monkeypatch, phenotype_subset())
    wire_gene_count(monkeypatch)
    serve_plasmodb_subset_searches(monkeypatch)
    _reports(monkeypatch, PHENOTYPE_SUBSET_SEARCH, PHENOTYPE_GENES.count)
    ctx = _ctx()
    await propose_readings(ctx, [_draft(analysisCut={"label": "berghei"})])

    [offered] = ctx.deps.state.domain.offered_readings.values()

    assert (
        "- berghei: berghei subset, the open study analysis. Place it with "
        "create_eda_step, no placement, and no volcano, the subset's genes."
    ) in picked_plan_text(offered, None).splitlines()


async def test_the_volcano_count_sends_the_step_create_eda_step_writes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    wire_analysis(
        monkeypatch, de_analysis(filters=[sample_filter()], with_computation=True)
    )
    wire_gene_count(monkeypatch, study=de_study, genes=DE_GENES)
    applied: list[Any] = []
    monkeypatch.setattr(
        eda_step, "apply_operations_and_commit", recording_commit(applied)
    )
    served = _reports(monkeypatch, COMPUTE_QUERY, 12)
    ctx = _ctx()
    await propose_readings(
        ctx, [_draft(analysisCut={"label": "up", "volcano": _UP.model_dump()})]
    )

    await eda_step.export_the_analysis(ctx, volcano=_UP)

    step = applied[0][0].step
    assert served.ran == [
        (step.search_name, {n: v.to_wire() for n, v in step.parameters.items()})
    ]


async def test_a_cut_that_keeps_no_gene_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    wire_analysis(
        monkeypatch, de_analysis(filters=[sample_filter()], with_computation=True)
    )
    wire_gene_count(monkeypatch, study=de_study, genes=DE_GENES)
    served = _reports(monkeypatch, COMPUTE_QUERY, 0)
    strict = {
        "label": "up",
        "volcano": {**_UP.model_dump(), "effect_size_threshold": 1000.0},
    }

    with pytest.raises(ProblemsRefusal) as refused:
        await propose_readings(_ctx(), [_draft(analysisCut=strict)])

    [problem] = refused.value.problems.found
    assert (problem.key.criterion, problem.key.search) == ("Study genes", "up")
    assert problem.sentence == (
        "At this cut the comparison keeps 0 of the 200 genes it tested; at the "
        "same thresholds 0 are higher in group B and 0 in group A. Loosen "
        "effect_size_threshold or significance_threshold, or change "
        "effect_direction."
    )
    assert served.ran == []


async def test_a_subset_of_samples_is_refused_with_the_tools_explore_holds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    wire_analysis(monkeypatch, de_analysis(filters=[sample_filter()]))
    wire_gene_count(monkeypatch, study=de_study, genes=DE_GENES)
    served = _reports(monkeypatch, COMPUTE_QUERY, 0)

    with pytest.raises(ProblemsRefusal) as refused:
        await propose_readings(_ctx(), [_draft(analysisCut={"label": "febrile"})])

    [problem] = refused.value.problems.found
    assert problem.sentence == SAMPLE_ONLY_FACTS
    assert served.ran == []


async def test_a_subset_with_an_unstated_cut_is_counted_without_a_card(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    wire_analysis(monkeypatch, de_analysis(filters=[sample_filter(), gene_filter()]))
    serve_plasmodb_subset_searches(monkeypatch)
    wire_gene_count(monkeypatch, study=de_study, genes=DE_GENES)
    served = _reports(monkeypatch, SUBSET_QUERY, DE_GENES.count)
    ctx = _ctx()

    result = await propose_readings(ctx, [_draft(analysisCut={"label": "reads"})])

    [proposed] = _PROPOSED.validate_python(result.return_value)
    assert proposed.gene_count == DE_GENES.count
    assert [search for search, _ in served.ran] == [SUBSET_QUERY]
    assert ctx.deps.state.domain.open_questions == []


async def test_a_plan_of_a_wrong_shape_reads_no_analysis(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    opened: list[object] = []

    async def _opened(conversation_id: object) -> None:
        opened.append(conversation_id)

    monkeypatch.setattr(_eda_step_cut, "open_analysis_of", _opened)
    misplaced = _draft(
        analysisCut={"label": "up"},
        structure={"kind": "leaf", "criterionId": "elsewhere"},
    )

    with pytest.raises(ProblemsRefusal):
        await propose_readings(_ctx(), [misplaced])

    assert opened == []


async def test_a_thread_with_no_open_analysis_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _none(*, conversation_id: object) -> None:
        del conversation_id

    monkeypatch.setattr(_eda_open, "bound_conversation_analysis", _none)
    ctx = _ctx()

    with pytest.raises(ModelRetry, match="no study open"):
        await propose_readings(ctx, [_draft(analysisCut={"label": "up"})])

    assert ctx.deps.state.domain.offered_readings == {}


async def test_a_stated_search_that_reads_an_analysis_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    list_searches_under(monkeypatch, "transcript", [PHENOTYPE_SUBSET_SEARCH])
    monkeypatch.setattr(
        analysis_kinds, "read_search_definition", recorded_eda_definition
    )
    served = _reports(monkeypatch, PHENOTYPE_SUBSET_SEARCH, PHENOTYPE_GENES.count)
    stated = {
        "label": "berghei",
        "searchName": PHENOTYPE_SUBSET_SEARCH,
        "parameters": {
            "eda_dataset_id": "DS_53f554ec6a",
            "eda_analysis_spec": '{"studyId": "DS_53f554ec6a"}',
        },
    }

    with pytest.raises(ProblemsRefusal) as refused:
        await propose_readings(_ctx(), [_draft(searches=[stated])])

    [problem] = refused.value.problems.found
    assert (problem.key.check, problem.key.search) == (
        Check.UNBUILT_EDA_CRITERION,
        "berghei",
    )
    assert problem.sentence == (
        f"{PHENOTYPE_SUBSET_SEARCH} reads a study analysis document, and "
        "Strategist writes that document from the conversation's open analysis. "
        "Leave it out of searches and name the analysis's genes with "
        "analysis_cut: its volcano with the comparison's cut, or no volcano for "
        "the subset's genes."
    )
    assert served.ran == []


async def test_create_eda_step_refuses_the_same_empty_cut(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    wire_analysis(
        monkeypatch, de_analysis(filters=[sample_filter()], with_computation=True)
    )
    wire_gene_count(monkeypatch, study=de_study, genes=DE_GENES)
    applied: list[Any] = []
    monkeypatch.setattr(
        eda_step, "apply_operations_and_commit", recording_commit(applied)
    )
    strict = _UP.model_copy(update={"effect_size_threshold": 1000.0})

    with pytest.raises(ModelRetry, match="keeps 0 of the 200 genes it tested"):
        await eda_step.export_the_analysis(_ctx(), volcano=strict)

    assert applied == []


def _shape_of(draft: ProposedReadingDraft) -> str:
    match drafted(draft):
        case Problems(found=(Problem(sentence=said),)):
            return said
        case held:
            raise AssertionError(held)


_PEPTIDE: dict[str, Any] = {
    "label": "peptide",
    "searchName": "GenesWithSignalPeptide",
    "parameters": {},
}


def test_a_plan_of_no_search_and_no_analysis_cut_is_refused() -> None:
    assert _shape_of(_draft()) == (
        "A proposal names one search or the analysis cut at least."
    )


def test_a_ranking_plan_takes_no_analysis_cut() -> None:
    ranked = {**_PEPTIDE, "weight": 1}

    said = _shape_of(_draft(searches=[ranked], analysisCut={"label": "up"}))

    assert said == (
        "A ranking plan scores each gene by the weights of its searches, and the "
        "analysis cut carries no weight. Leave out the weights or the analysis cut."
    )


def test_the_analysis_cut_is_a_leaf_the_structure_names() -> None:
    said = _shape_of(
        _draft(
            searches=[_PEPTIDE],
            analysisCut={"label": "up"},
            structure={"kind": "leaf", "criterionId": "peptide"},
        )
    )

    assert said == (
        "The structure leaves out up. Every search of a reading is in its structure."
    )


def test_a_cut_on_the_left_of_a_minus_is_refused_with_the_plans_that_work() -> None:
    said = _shape_of(
        _draft(
            searches=[_PEPTIDE],
            analysisCut={"label": "up"},
            structure={
                "kind": "combine",
                "operator": "MINUS",
                "inputs": [
                    {"kind": "leaf", "criterionId": "up"},
                    {"kind": "leaf", "criterionId": "peptide"},
                ],
            },
        )
    )

    assert said == (
        "The analysis cut up is the plan's only search, or the right input of the "
        "plan's top combine in a plan without onto_strategy: its step joins the "
        "result of the other searches. Plans that work: up alone, joined to the "
        "thread's strategy with onto_strategy when the thread holds one; the other "
        "searches combined at the top with up on the right by INTERSECT, UNION or "
        "MINUS, without onto_strategy."
    )


async def test_a_cut_alone_over_a_strategy_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    wire_analysis(
        monkeypatch, de_analysis(filters=[sample_filter()], with_computation=True)
    )
    wire_gene_count(monkeypatch, study=de_study, genes=DE_GENES)
    served = _reports(monkeypatch, COMPUTE_QUERY, 12)
    opened: list[object] = []

    async def _opened(conversation_id: object) -> None:
        opened.append(conversation_id)

    monkeypatch.setattr(_eda_step_cut, "open_analysis_of", _opened)
    ctx = lead_run_context(
        site_id="plasmodb", strategy_session=session_with(leaf("a"), {"a": 100})
    )
    alone = _draft(analysisCut={"label": "up", "volcano": _UP.model_dump()})

    with pytest.raises(ProblemsRefusal) as refused:
        await propose_readings(ctx, [alone])

    [problem] = refused.value.problems.found
    assert problem.sentence == (
        "The conversation holds a strategy, and the analysis's step joins a "
        "strategy but does not take its place. Join the cut to the strategy with "
        "onto_strategy."
    )
    assert (served.ran, opened) == ([], [])
