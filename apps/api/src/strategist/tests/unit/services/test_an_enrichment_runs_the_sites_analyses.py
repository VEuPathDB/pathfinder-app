from __future__ import annotations

import pytest
from veupathdb import JSONObject
from veupathdb_mcp.wdk.enrichment import EnrichmentResult, parse_enrichment_terms

from strategist.services.enrichment import (
    GENES_SHOWN,
    TERMS_SHOWN,
    AnalysisTerms,
    StepEnrichment,
    enrich_step,
    enrichment_line,
    shown_terms,
)
from strategist.tests._support.enrichment_wire import (
    P3D7,
    SITE,
    recorded_enrichment,
)

_TOXOPLASMA = "Toxoplasma gondii ME49"


async def _recorded() -> StepEnrichment:
    with recorded_enrichment() as wire:
        return await enrich_step(
            SITE,
            wire.step_id,
            ["go_function", "go_process", "go_component", "pathway"],
            organism=None,
            step_name="the result",
        )


async def test_each_analysis_reads_its_terms_by_the_sites_field_names() -> None:
    enriched = await _recorded()

    assert [
        (a.analysis_type, a.genes_analyzed, a.terms_found, a.terms[0].term_id)
        for a in enriched.analyses
    ] == [
        ("go_function", 80, 40, "GO:0004197"),
        ("go_process", 80, 51, "GO:0051701"),
        ("go_component", 80, 25, "GO:0044217"),
        ("pathway", 80, 2, "ec00071"),
    ]
    top = enriched.analyses[0].terms[0]
    assert (top.term_name, top.gene_count, top.background_count, top.genes) == (
        "cysteine-type endopeptidase activity",
        7,
        26,
        [f"PF3D7_02{n:03d}00" for n in range(74, 81)],
    )
    assert pytest.approx(
        [
            16.09,
            23.74,
            1.41553683109687e-07,
            1.8968193536698056e-05,
            1.8968193536698056e-05,
        ]
    ) == [top.fold_enrichment, top.odds_ratio, top.p_value, top.fdr, top.bonferroni]
    assert [(t.term_name, t.pathway_source) for t in enriched.analyses[3].terms] == [
        ("Fatty acid degradation", "KEGG"),
        ("Fatty acid biosynthesis", "KEGG"),
    ]


async def test_the_analyses_run_on_the_step_under_the_one_organism_it_holds() -> None:
    with recorded_enrichment() as wire:
        await enrich_step(
            SITE,
            wire.step_id,
            ["go_process", "pathway"],
            organism=None,
            step_name="the result",
        )

    assert sorted(
        (
            asked.analysis_name,
            asked.parameters.get("goAssociationsOntologies"),
            asked.parameters["organism"],
        )
        for asked in wire.created
    ) == [
        ("go-enrichment", "Biological Process", P3D7),
        ("pathway-enrichment", None, P3D7),
    ]


async def test_a_result_of_two_organisms_is_refused_and_names_both() -> None:
    with recorded_enrichment(organisms=(P3D7, _TOXOPLASMA)) as wire:
        enriched = await enrich_step(
            SITE,
            wire.step_id,
            ["go_process", "pathway"],
            organism=None,
            step_name="the result",
        )

    assert wire.created == []
    assert [(a.terms, a.terms_found) for a in enriched.analyses] == [([], 0), ([], 0)]
    assert all(
        a.error is not None and P3D7 in a.error and _TOXOPLASMA in a.error
        for a in enriched.analyses
    )


async def test_a_named_organism_is_the_background_of_a_result_of_two() -> None:
    held = {_TOXOPLASMA: 50, P3D7: 30}
    with recorded_enrichment(organisms=(_TOXOPLASMA, P3D7), genes=held) as wire:
        enriched = await enrich_step(
            SITE, wire.step_id, ["pathway"], organism=P3D7, step_name="the result"
        )

    assert [asked.parameters["organism"] for asked in wire.created] == [P3D7]
    assert (enriched.organism, enriched.analyses[0].terms_found) == (P3D7, 2)
    assert enriched.analyses[0].genes_analyzed == 30


async def test_a_second_enrichment_reads_the_analyses_the_first_added() -> None:
    with recorded_enrichment() as wire:
        runs = [
            await enrich_step(
                SITE,
                wire.step_id,
                ["go_process", "pathway"],
                organism=None,
                step_name="the result",
            )
            for _ in range(2)
        ]

    assert sorted(asked.analysis_name for asked in wire.created) == [
        "go-enrichment",
        "pathway-enrichment",
    ]
    assert [[a.terms_found for a in run.analyses] for run in runs] == [[51, 2]] * 2


async def test_an_analysis_shows_its_best_terms_and_a_terms_first_genes() -> None:
    enriched = await _recorded()

    process = enriched.analyses[1]
    shown = [t.p_value or 0.0 for t in process.terms]
    assert (len(process.terms), shown == sorted(shown)) == (TERMS_SHOWN, True)
    assert [(t.gene_count, len(t.genes)) for t in process.terms[:3]] == [
        (38, GENES_SHOWN),
        (38, GENES_SHOWN),
        (38, GENES_SHOWN),
    ]


def test_a_word_term_is_the_word_and_the_product_text_the_site_names_it_by() -> None:
    row: JSONObject = {
        "word": "kinase",
        "pathwayName": "protein kinase, putative",
        "bgdGenes": "200",
        "resultGenes": "42",
        "foldEnrich": "1.8",
        "oddsRatio": "2.1",
        "pValue": "0.005",
        "benjamini": "0.02",
        "bonferroni": "0.06",
    }
    result = EnrichmentResult(
        analysis_type="word",
        terms=parse_enrichment_terms([row], "word"),
        total_genes_analyzed=280,
    )

    shown = shown_terms(result)

    assert (
        shown.terms_found,
        shown.terms[0].term_id,
        shown.terms[0].term_name,
        shown.terms[0].gene_count,
    ) == (1, "kinase", "protein kinase, putative", 42)


def test_the_line_counts_the_terms_of_each_analysis_and_names_a_refusal() -> None:
    enriched = StepEnrichment(
        wdk_step_id=1,
        step_name="the result",
        analyses=[
            AnalysisTerms(
                analysis_type="go_process", genes_analyzed=80, terms_found=51
            ),
            AnalysisTerms(analysis_type="pathway", genes_analyzed=80, terms_found=1),
            AnalysisTerms(analysis_type="word", error="two organisms"),
        ],
    )

    assert enrichment_line(enriched) == (
        "GO biological process: 51 terms; pathway: 1 term; word: not run"
    )
