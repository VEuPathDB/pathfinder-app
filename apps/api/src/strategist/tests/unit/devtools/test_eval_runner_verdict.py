"""An expression is judged against the taxonomy of the case's site."""

from __future__ import annotations

import datetime

import pytest
from pydantic_evals.evaluators import EvaluatorContext
from pydantic_evals.otel import SpanTree
from veupathdb.domain.parameters import PhyleticTree
from veupathdb.wdk import WDKAnswer, ortho_taxonomy_of

from strategist.devtools import eval_runner
from strategist.devtools.eval_runner import CaseVerdict
from strategist.evals.case import (
    CaseProvenance,
    EvalCase,
    ExpectedOutcome,
    GatePlan,
    RecordedCount,
)
from strategist.evals.distance import ComparisonNode
from strategist.evals.scoring import ObservedOutcome
from strategist.tests.unit.evals._phyletic import clade_tree


def _phyletic_case() -> EvalCase:
    return EvalCase(
        name="orthomcl-single-copy",
        turns=["List the groups with one protein in every apicomplexan genome."],
        site_id="orthomcl",
        assistant_id="strategist",
        rationale="pins single copy over a clade",
        expected=ExpectedOutcome(
            builds_strategy=True,
            expressions={"GroupsByPhyleticPattern": ["APIC=139T AND APIC=139"]},
            root_count=RecordedCount(
                count=2, build="8.2", measured_on=datetime.date(2026, 10, 21)
            ),
        ),
        gates=GatePlan(policy="auto"),
        provenance=CaseProvenance(
            site="orthomcl",
            assistant="strategist",
            origin="cataloged-failure",
            reference="an-item.md",
            added_at="2026-10-21",
        ),
    )


def _context(case: EvalCase) -> EvaluatorContext[EvalCase, ObservedOutcome, None]:
    return EvaluatorContext[EvalCase, ObservedOutcome, None](
        name=case.name,
        inputs=case,
        metadata=None,
        expected_output=None,
        output=ObservedOutcome(
            built_strategy=True,
            root_count=2,
            tree=ComparisonNode(
                search_name="GroupsByPhyleticPattern",
                parameters={"phyletic_expression": "APIC=139 AND APIC=139T"},
            ),
        ),
        duration=0.0,
        _span_tree=SpanTree(),
        attributes={},
        metrics={},
    )


def test_the_verdict_reads_the_taxonomy_of_the_case_site() -> None:
    context = _context(_phyletic_case())
    taxonomy = clade_tree({"APIC": 139})

    verdicts = [
        CaseVerdict(builds={"orthomcl": "8.2"}, taxonomies=held).evaluate(context)
        for held in ({"orthomcl": taxonomy}, {})
    ]

    assert verdicts == ["pass", "fail"]


def _answer(*, tables: bool) -> WDKAnswer:
    rows = {
        "RootTaxons": [
            {"orthomcl_clade_id": "1", "taxon_abbrev": "APIC", "name": "Apicomplexa"}
        ],
        "Taxons": [
            {
                "orthomcl_clade_id": "2",
                "parent_id": "1",
                "three_letter_abbrev": "pfal",
                "name": "Plasmodium falciparum 3D7",
            }
        ],
    }
    return WDKAnswer.model_validate(
        {
            "meta": {
                "totalCount": 1,
                "responseCount": 1,
                "displayTotalCount": 1,
                "viewTotalCount": 1,
                "displayViewTotalCount": 1,
                "recordClassName": "helper",
            },
            "records": [{"id": [], "tables": rows if tables else {}}],
        }
    )


async def test_the_taxonomy_is_read_only_for_a_site_whose_cases_state_expressions(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    read: list[str] = []

    async def taxonomy(site_id: str) -> PhyleticTree | None:
        read.append(site_id)
        return ortho_taxonomy_of(_answer(tables=site_id == "orthomcl"))

    monkeypatch.setattr(eval_runner, "ortho_taxonomy", taxonomy)
    phyletic = _phyletic_case()
    cases = [
        phyletic,
        phyletic.model_copy(update={"site_id": "toxodb"}),
        phyletic.model_copy(update={"site_id": "plasmodb", "expected": _plain()}),
    ]

    taxonomies = await eval_runner.read_taxonomies(cases)

    assert read == ["orthomcl", "toxodb"]
    assert {
        site: tree.genomes_under(["APIC"]) for site, tree in taxonomies.items()
    } == {"orthomcl": {"pfal"}}


def _plain() -> ExpectedOutcome:
    return ExpectedOutcome(builds_strategy=True)
