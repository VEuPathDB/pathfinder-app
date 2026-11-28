"""The build gate and the ledger ground a requirement on the same evidence."""

from __future__ import annotations

import pytest
from veupathdb.domain.parameters import PhyleticTree, StringValue
from veupathdb.testing.wdk_fixtures import load_recorded
from veupathdb.wdk import WDKSearchResponse, phyletic_tree_of

from strategist.ai.graph.state import StrategyDomainState
from strategist.ai.lead.derive import derive_ledger, unmet_requirements
from strategist.ai.lead.sub_agent_dispatch import build_the_spec
from strategist.domain.strategy.constraints import (
    Constraint,
    ConstraintKind,
    ConstraintSource,
    ConstraintStatus,
    OrthologValue,
)
from strategist.domain.strategy.data_marks import DataMarks
from strategist.domain.strategy.operational_spec import (
    BoundValue,
    Criterion,
    OperationalSpec,
    SpecStructure,
    StructureNode,
)
from strategist.domain.strategy.spec_fold import fold_option_criteria
from strategist.platform.refusals import ProblemsRefusal
from strategist.tests._support.user_dataset_doubles import UPLOAD_DATASET
from strategist.tests.unit.ai.lead.conftest import (
    lead_deps,
    linking_rna_seq,
    pipeline_state,
    rna_seq_requirement,
)

_PROFILE = "GenesByProfileSimilarity"
_PATTERN = "GenesByOrthologPattern"
_TG = "Toxoplasma gondii ME49"
_ORTHOLOGS = Constraint(
    id="r_orthologs",
    kind=ConstraintKind.ORTHOLOG,
    requested_value=f"orthologs in {_TG}",
    label=f"orthologs in {_TG}",
    source=ConstraintSource.USER_EXPLICIT,
    quote=f"orthologs in {_TG}",
    value=OrthologValue(organisms=[_TG]),
)


def _leaf(criterion: Criterion) -> OperationalSpec:
    return OperationalSpec(
        goal="genes",
        criteria=[criterion],
        structure=SpecStructure(
            root=StructureNode(kind="leaf", criterion_id=criterion.id)
        ),
    )


def _on_a_microarray() -> OperationalSpec:
    return _leaf(
        linking_rna_seq(
            Criterion(
                id="c_profile",
                text="genes with a similar expression profile",
                search_name=_PROFILE,
                record_class="transcript",
            )
        )
    )


def _through_a_profile() -> OperationalSpec:
    return _leaf(
        Criterion(
            id="c_pattern",
            text="genes with orthologs in P. vivax",
            search_name=_PATTERN,
            record_class="transcript",
            resolved_params={
                "included_species": BoundValue(
                    value=StringValue(value="pviv"), source="stated"
                )
            },
        )
    )


def _pattern_tree() -> PhyleticTree:
    recorded = WDKSearchResponse.model_validate(
        load_recorded("search_genes_by_ortholog_pattern").json_body()
    )
    tree = phyletic_tree_of(recorded.search_data.parameters or [])
    assert tree is not None
    return tree


_MICROARRAY = DataMarks(
    searches={_PROFILE: "DNA Microarray Assay"}, read_for=frozenset({_PROFILE})
)
_CASES = [
    pytest.param(
        rna_seq_requirement(),
        _on_a_microarray(),
        _MICROARRAY,
        "asked rna_seq, the steps that link it run on microarray",
        id="data_type",
    ),
    pytest.param(
        _ORTHOLOGS,
        _through_a_profile(),
        DataMarks(trees={_PATTERN: _pattern_tree()}),
        f"asked orthologs in {_TG}, and no step of the strategy carries records "
        "to orthologs",
        id="orthologs",
    ),
]


@pytest.mark.parametrize(("asked", "spec", "marks", "note"), _CASES)
async def test_the_gate_refuses_what_the_ledger_shows_unmet(
    asked: Constraint, spec: OperationalSpec, marks: DataMarks, note: str
) -> None:
    domain = StrategyDomainState(
        requirements=[asked], operational_spec=spec, data_marks=marks
    )
    state = pipeline_state(domain=domain)

    with pytest.raises(ProblemsRefusal) as refused:
        await build_the_spec(lead_deps(state), call_id="call_build")
    [shown] = [
        g
        for g in derive_ledger(state, None).constraints.grounded
        if g.constraint.id == asked.id
    ]

    assert (
        f"The requirement '{asked.requested_value}' is not met by any step: {note}."
        in str(refused.value)
    )
    assert (shown.status, shown.note, shown.blocks) == (
        ConstraintStatus.SUBSTITUTED,
        note,
        True,
    )


_DESEQ = "GenesByDESeqUserDataset"


def _on_the_upload(step_id: str, upload: str, *, stated: bool) -> Criterion:
    return Criterion(
        id=step_id,
        text="genes the DESeq upload keeps",
        search_name=_DESEQ,
        record_class="transcript",
        resolved_params={
            "eda_dataset_id": BoundValue(
                value=StringValue(value=upload),
                source="stated" if stated else "default",
            )
        },
    )


def test_the_gate_reads_the_mark_of_the_upload_a_folded_option_carries() -> None:
    spec = OperationalSpec(
        goal="genes up in my DESeq upload",
        criteria=[
            linking_rna_seq(_on_the_upload("c_deseq", "", stated=False)),
            _on_the_upload("c_option", UPLOAD_DATASET, stated=True),
        ],
        structure=SpecStructure(
            root=StructureNode(kind="leaf", criterion_id="c_deseq")
        ),
    )
    marks = DataMarks(
        uploads={UPLOAD_DATASET: "rnaseqrc"},
        upload_params={_DESEQ: "eda_dataset_id"},
        read_for=frozenset({_DESEQ}),
    )
    state = pipeline_state(
        domain=StrategyDomainState(
            requirements=[rna_seq_requirement()], data_marks=marks
        )
    )
    folded = fold_option_criteria(spec).spec
    state.domain.operational_spec = folded

    [shown] = derive_ledger(state, None).constraints.grounded
    assert (unmet_requirements(state, None, folded), shown.status) == (
        [],
        ConstraintStatus.GROUNDED,
    )
