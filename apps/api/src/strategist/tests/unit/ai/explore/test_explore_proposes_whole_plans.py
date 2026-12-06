from __future__ import annotations

from typing import Any

import pytest
from pydantic import TypeAdapter, ValidationError
from pydantic_ai import ModelRetry
from veupathdb.domain.strategy import CombineOp

from strategist.ai.explore import explore_tools
from strategist.ai.explore.explore_tools import ProposedCount, propose_readings
from strategist.domain.comparison_facts import ComparedVariant
from strategist.domain.refusal import Problem, Problems, RefusalKey
from strategist.domain.root_genes import RootGenes
from strategist.domain.strategy.reading_plan import OntoStrategy
from strategist.domain.strategy.revision import step_revision, strategy_revision
from strategist.domain.unread import Unread
from strategist.services.experiment.reading_count import (
    ProposedReading,
    ProposedReadingDraft,
    drafted,
)
from strategist.tests._support.explore_turns import (
    GENE_TYPE_REPORT,
    SIGNAL_PEPTIDE_REPORT,
    SITE,
    proposal_counts,
    serve_recorded_readings,
)
from strategist.tests._support.recorded_counts import recorded_count
from strategist.tests._support.run_context import lead_run_context
from strategist.tests.unit.ai.tools._strategy_edit_stubs import leaf, session_with
from strategist_scripted.models.arc_args import SIGNALP_VERSIONS
from strategist_scripted.models.site_values import SiteValues
from strategist_scripted.models.strategy_specs import GENE_TYPE, SIGNAL_PEPTIDE

_ORGANISM = [SiteValues.for_site(SITE).organism]
_PEPTIDE: dict[str, Any] = {
    "label": "peptide",
    "searchName": SIGNAL_PEPTIDE,
    "parameters": {
        "organism": _ORGANISM,
        "signalp_version": SIGNALP_VERSIONS[0],
    },
}
_CODING: dict[str, Any] = {
    "label": "coding",
    "searchName": GENE_TYPE,
    "parameters": {
        "organism": _ORGANISM,
        "geneType": ["protein coding"],
    },
}
_MINUS = {
    "kind": "combine",
    "operator": "MINUS",
    "inputs": [
        {"kind": "leaf", "criterionId": "coding"},
        {"kind": "leaf", "criterionId": "peptide"},
    ],
}


_PROPOSED: TypeAdapter[list[ProposedCount]] = TypeAdapter(list[ProposedCount])


def _proposal(**fields: Any) -> ProposedReadingDraft:
    return ProposedReadingDraft.model_validate({"title": "a plan", **fields})


async def test_a_combined_proposal_is_counted_and_kept(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    serve_recorded_readings(monkeypatch)
    ctx = lead_run_context(site_id=SITE)

    result = await propose_readings(
        ctx,
        [
            _proposal(
                title="Coding genes with no signal peptide",
                searches=[_CODING, _PEPTIDE],
                structure=_MINUS,
            )
        ],
    )

    expected = recorded_count(GENE_TYPE_REPORT) - recorded_count(SIGNAL_PEPTIDE_REPORT)
    [proposed] = _PROPOSED.validate_python(result.return_value)
    domain = ctx.deps.state.domain
    assert proposed.gene_count == expected
    assert proposed.label == "Coding genes with no signal peptide"
    assert " MINUS " in proposed.plan
    assert proposal_counts(ctx.deps.state.domain) == {proposed.label: expected}
    assert ctx.deps.state.turn_markers.proposed_readings == [proposed.label]
    assert [c.id for c in domain.offered_readings[proposed.label].spec.criteria] == [
        "coding",
        "peptide",
    ]


async def test_one_search_needs_no_structure(monkeypatch: pytest.MonkeyPatch) -> None:
    serve_recorded_readings(monkeypatch)
    ctx = lead_run_context(site_id=SITE)

    result = await propose_readings(ctx, [_proposal(searches=[_PEPTIDE])])

    assert [p.gene_count for p in _PROPOSED.validate_python(result.return_value)] == [
        recorded_count(SIGNAL_PEPTIDE_REPORT)
    ]


async def test_words_beside_the_plan_are_kept_with_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    serve_recorded_readings(monkeypatch)
    ctx = lead_run_context(site_id=SITE)
    also = "Then map the result to orthologs in Plasmodium berghei."

    result = await propose_readings(ctx, [_proposal(searches=[_PEPTIDE], also=also)])

    [proposed] = _PROPOSED.validate_python(result.return_value)
    assert proposed.also == also
    assert ctx.deps.state.domain.offered_readings[proposed.label].also == also


async def test_two_proposals_of_one_plan_are_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    serve_recorded_readings(monkeypatch)
    ctx = lead_run_context(site_id=SITE)

    with pytest.raises(ModelRetry):
        await propose_readings(
            ctx,
            [
                _proposal(title="one", searches=[_PEPTIDE]),
                _proposal(title="two", searches=[_PEPTIDE]),
            ],
        )

    assert ctx.deps.state.domain.offered_readings == {}


def _shape_of(draft: ProposedReadingDraft) -> str:
    match drafted(draft):
        case Problems(found=(Problem(key=key, sentence=said),)):
            assert key == RefusalKey(check="proposal_shape", criterion="a plan")
            return said
        case held:
            raise AssertionError(held)


def test_two_searches_need_a_structure() -> None:
    said = _shape_of(_proposal(searches=[_CODING, _PEPTIDE]))

    assert "states how its 2 searches combine" in said


def test_a_structure_that_leaves_out_a_search_is_refused() -> None:
    said = _shape_of(
        _proposal(
            searches=[_CODING, _PEPTIDE],
            structure={"kind": "leaf", "criterionId": "coding"},
        )
    )

    assert "leaves out peptide" in said


def test_a_proposal_of_a_bad_shape_cannot_be_built() -> None:
    with pytest.raises(ValidationError, match="leaves out peptide"):
        ProposedReading.model_validate(
            {
                "title": "a plan",
                "searches": [_CODING, _PEPTIDE],
                "structure": {"kind": "leaf", "criterionId": "coding"},
            }
        )


def test_a_proposal_of_a_good_shape_is_drafted_whole() -> None:
    draft = _proposal(searches=[_CODING, _PEPTIDE], structure=_MINUS)

    assert drafted(draft) == ProposedReading.model_validate(
        draft.model_dump(by_alias=True)
    )


async def test_a_later_call_replaces_the_turns_proposals(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    serve_recorded_readings(monkeypatch)
    ctx = lead_run_context(site_id=SITE)
    await propose_readings(ctx, [_proposal(searches=[_PEPTIDE])])

    result = await propose_readings(
        ctx,
        [_proposal(title="later", searches=[_CODING, _PEPTIDE], structure=_MINUS)],
    )

    [proposed] = _PROPOSED.validate_python(result.return_value)
    assert ctx.deps.state.turn_markers.proposed_readings == [proposed.label]


async def test_one_title_for_two_plans_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    serve_recorded_readings(monkeypatch)
    ctx = lead_run_context(site_id=SITE)

    with pytest.raises(ModelRetry, match="same title"):
        await propose_readings(
            ctx,
            [
                _proposal(title="signal", searches=[_PEPTIDE]),
                _proposal(title="signal", searches=[_CODING]),
            ],
        )


async def test_a_ranking_proposal_counts_its_genes_by_score(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    serve_recorded_readings(monkeypatch)
    ctx = lead_run_context(site_id=SITE)
    ranked = [{**_CODING, "weight": 1}, {**_PEPTIDE, "weight": 1}]

    result = await propose_readings(ctx, [_proposal(title="Ranked", searches=ranked)])

    coding = recorded_count(GENE_TYPE_REPORT)
    peptide = recorded_count(SIGNAL_PEPTIDE_REPORT)
    [proposed] = _PROPOSED.validate_python(result.return_value)
    assert (proposed.gene_count, proposed.scores) == (
        coding,
        {2: peptide, 1: coding - peptide},
    )
    assert ctx.deps.state.turn_markers.comparisons[-1].variants == [
        ComparedVariant(label="Ranked", gene_count=coding),
        ComparedVariant(label="Ranked: score 2 of 2", gene_count=peptide),
        ComparedVariant(label="Ranked: score 1 of 2", gene_count=coding - peptide),
    ]


async def test_one_refusal_names_every_search_a_plan_gets_wrong(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    serve_recorded_readings(monkeypatch)
    wrong_organism = ["no such organism"]
    peptide = {
        **_PEPTIDE,
        "parameters": {**_PEPTIDE["parameters"], "organism": wrong_organism},
    }
    coding = {
        **_CODING,
        "parameters": {**_CODING["parameters"], "organism": wrong_organism},
    }

    with pytest.raises(ModelRetry) as refused:
        await propose_readings(
            lead_run_context(site_id=SITE),
            [_proposal(searches=[coding, peptide], structure=_MINUS)],
        )

    assert [
        line.split(":", 1)[0].removeprefix("1. ").removeprefix("2. ")
        for line in refused.value.message.splitlines()[1:]
    ] == ["coding", "peptide"]


_HELD = ("PF3D7_0000000", "PF3D7_0000001", "PF3D7_9999999")


def _held_by_the_thread(
    monkeypatch: pytest.MonkeyPatch, genes: RootGenes | Unread
) -> list[str]:
    asked: list[str] = []

    async def _genes(
        db_session_factory: object,
        *,
        conversation_id: object,
        site_id: str,
        revision: str,
    ) -> RootGenes | Unread:
        del db_session_factory, conversation_id, site_id
        asked.append(revision)
        return genes

    monkeypatch.setattr(explore_tools, "genes_of_the_strategy", _genes)
    return asked


def _onto(operator: str, **fields: Any) -> ProposedReadingDraft:
    return _proposal(
        title="Signal peptides of the strategy",
        searches=[_PEPTIDE],
        ontoStrategy=operator,
        **fields,
    )


async def test_a_plan_onto_the_strategy_counts_from_the_strategys_genes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    served = serve_recorded_readings(monkeypatch)
    asked = _held_by_the_thread(monkeypatch, RootGenes(total=3, ids=_HELD))
    session = session_with(leaf("taxon"), {"taxon": 100})
    ctx = lead_run_context(site_id=SITE, strategy_session=session)
    graph = session.get_graph(None)
    assert graph is not None

    result = await propose_readings(ctx, [_onto("INTERSECT")])

    [proposed] = _PROPOSED.validate_python(result.return_value)
    offered = ctx.deps.state.domain.offered_readings[proposed.label]
    assert proposed.gene_count == 2
    assert offered.onto == OntoStrategy(
        operator=CombineOp.INTERSECT,
        root_step_id="taxon",
        root_revision=step_revision(graph.steps, "taxon"),
    )
    assert proposed.plan.startswith("The current strategy INTERSECT Predicted Signal")
    assert asked == [strategy_revision(graph.to_strategy_ast())]
    assert [name for name, _ in served.ran] == [_PEPTIDE["searchName"]]


async def test_a_plan_onto_a_strategy_whose_genes_are_unread_is_not_counted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    served = serve_recorded_readings(monkeypatch)
    _held_by_the_thread(
        monkeypatch, Unread(reason="the strategy's root is not on the site")
    )
    session = session_with(leaf("taxon"), {"taxon": 100})
    ctx = lead_run_context(site_id=SITE, strategy_session=session)

    result = await propose_readings(ctx, [_onto("MINUS")])

    [proposed] = _PROPOSED.validate_python(result.return_value)
    assert (proposed.gene_count, proposed.not_counted) == (
        None,
        (
            "The current strategy's genes were not read: the strategy's root is "
            "not on the site."
        ),
    )
    assert served.ran == []


async def test_a_plan_onto_the_strategy_is_refused_when_the_thread_holds_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    serve_recorded_readings(monkeypatch)
    ctx = lead_run_context(site_id=SITE)

    with pytest.raises(ModelRetry, match="holds no strategy to build onto"):
        await propose_readings(ctx, [_onto("UNION")])

    assert ctx.deps.state.domain.offered_readings == {}


def test_a_plan_joins_the_strategy_only_by_a_counted_operator() -> None:
    said = _shape_of(_proposal(searches=[_PEPTIDE], ontoStrategy="RMINUS"))

    assert said == (
        "onto_strategy joins the plan to the strategy by INTERSECT, UNION or "
        "MINUS, not RMINUS."
    )


def test_a_ranking_plan_is_not_built_onto_the_strategy() -> None:
    ranked = [{**_CODING, "weight": 1}, {**_PEPTIDE, "weight": 2}]

    said = _shape_of(_proposal(searches=ranked, ontoStrategy="UNION"))

    assert said == (
        "A ranking plan scores each gene by the weights of its own searches, and "
        "the strategy's genes carry no weight, so a ranking plan does not build "
        "onto the strategy. Leave out the weights or onto_strategy."
    )


async def test_one_plan_alone_and_onto_the_strategy_is_two_plans(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    serve_recorded_readings(monkeypatch)
    _held_by_the_thread(monkeypatch, RootGenes(total=3, ids=_HELD))
    session = session_with(leaf("taxon"), {"taxon": 100})
    ctx = lead_run_context(site_id=SITE, strategy_session=session)

    result = await propose_readings(
        ctx, [_proposal(title="alone", searches=[_PEPTIDE]), _onto("INTERSECT")]
    )

    assert [p.gene_count for p in _PROPOSED.validate_python(result.return_value)] == [
        recorded_count(SIGNAL_PEPTIDE_REPORT),
        2,
    ]
