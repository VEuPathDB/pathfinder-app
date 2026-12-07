from __future__ import annotations

import pytest
from veupathdb.domain.parameters import (
    MultiPickValue,
    SinglePickValue,
    StringValue,
    leaf_terms,
)

from strategist.ai.tools.standalone._variant_judgement import judged_variant
from strategist.domain.refusal import Check, Problems
from strategist.domain.strategy.expression_handles import StatedContext
from strategist.services.experiment.variant_comparison import VariantSpec
from strategist.tests._support.param_infos import sheet_of
from strategist.tests._support.recorded_searches import (
    serve_variant_judgement,
    serve_variant_verdict,
    suite_response,
    suite_search,
)

_INTERPRO = suite_response("search_genes_by_interpro_domain_under_pf3d7_pfam")
_TEXT = suite_search("search_genes_by_text")
_RECORDED_REQUEST = VariantSpec(
    label="Pfam domains",
    search_name="GenesByInterproDomain",
    record_type="transcript",
    parameters={
        "organism": MultiPickValue(values=["Plasmodium falciparum 3D7"]),
        "domain_database": SinglePickValue(value="Pfam"),
    },
)


async def test_the_verdict_wdk_casts_on_a_variants_values_refuses_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    serve_variant_verdict(monkeypatch, _INTERPRO)

    judged = await judged_variant(
        StatedContext(site_id="plasmodb"), _RECORDED_REQUEST, {}
    )

    assert isinstance(judged, Problems)
    assert [(p.key.check, p.key.parameter, p.sentence) for p in judged.found] == [
        (Check.STATED_VALUE, "domain_typeahead", "Cannot be empty."),
        (Check.STATED_VALUE, "domain_accession", "Cannot be empty."),
    ]


def _a_branch() -> tuple[str, list[str]]:
    organisms = next(
        p for p in _TEXT.parameters or [] if p.name == "text_search_organism"
    )
    for entry in sheet_of([organisms])[0].vocabulary():
        leaves = leaf_terms(organisms.vocabulary, [entry.value])
        if leaves is not None and leaves != [entry.value]:
            return entry.value, leaves
    msg = "the recorded organism tree holds no branch"
    raise AssertionError(msg)


async def test_a_judged_variant_sends_the_canonical_values_and_the_held_ones(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    serve_variant_judgement(monkeypatch, [_TEXT])
    branch, leaves = _a_branch()
    held = StringValue(value='"polar tube protein"')
    spec = VariantSpec(
        label="Branch",
        search_name="GenesByText",
        record_type="transcript",
        parameters={
            "text_search_organism": MultiPickValue(values=[branch]),
            "text_expression": held,
            "text_fields": MultiPickValue(values=["product"]),
        },
    )

    judged = await judged_variant(
        StatedContext(site_id="plasmodb"), spec, {"text_expression": held}
    )

    assert isinstance(judged, VariantSpec)
    assert judged.parameters["text_search_organism"] == MultiPickValue(values=leaves)
    assert judged.parameters["text_expression"] == held
