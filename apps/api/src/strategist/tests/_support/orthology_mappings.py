"""A Pfam domain search on one organism INTERSECT an experiment search of
another, and the spec that maps the experiment side by orthology."""

from __future__ import annotations

from veupathdb.domain.parameters import MultiPickValue, SinglePickValue, StringValue
from veupathdb.domain.strategy import CombineOp
from veupathdb_mcp.catalog import format_param_info_typed

from strategist.domain.strategy.constraints import (
    Constraint,
    ConstraintKind,
    ConstraintSource,
)
from strategist.domain.strategy.operational_spec import (
    Criterion,
    OperationalSpec,
    SpecStructure,
    StructureNode,
)
from strategist.domain.strategy.organism_remedy import OrthologyReach
from strategist.domain.strategy.organism_scope import NAMES_ONLY
from strategist.tests._support.bound_values import bound
from strategist.tests._support.recorded_searches import suite_search

ME49 = "Toxoplasma gondii ME49"
GT1 = "Toxoplasma gondii GT1"
PF3D7 = "Plasmodium falciparum 3D7"
PBANKA = "Plasmodium berghei ANKA"
PVP01 = "Plasmodium vivax P01"
BRADYZOITE = "GenesByMicroarraytgonME49_microarrayExpression_White_GSE16037_Tz-Bz_RSRC"
LIVER = "GenesByRNASeqpberANKA_Moreno_Pb_Liver_Infection_ebi_rnaSeq_RSRC"
_DEFINITION = suite_search("search_genes_by_orthologs_toxodb")
_SHEET = format_param_info_typed(_DEFINITION.parameters or [], organism="organism")


def organism_requirement(entry: str) -> Constraint:
    return Constraint.model_validate(
        {
            "id": "r_organism",
            "kind": ConstraintKind.ORGANISM,
            "requestedValue": entry,
            "label": entry,
            "source": ConstraintSource.USER_EXPLICIT,
            "value": {"kind": "organism", "organism": entry},
        }
    )


def kinases(organism: str) -> Criterion:
    return Criterion(
        id="c_kinase",
        text=f"{organism} genes with a protein kinase domain",
        search_name="GenesByInterproDomain",
        record_class="transcript",
        role="seed",
        organism_param="organism",
        resolved_params=bound(
            {
                "organism": MultiPickValue(values=[organism]),
                "domain_database": SinglePickValue(value="Pfam"),
                "domain_typeahead": MultiPickValue(values=["PF00069"]),
            }
        ),
    )


def experiment(search_name: str, organism: str) -> Criterion:
    return Criterion(
        id="c_stage",
        text="genes expressed higher in the later stage",
        search_name=search_name,
        record_class="transcript",
        dataset_organisms=[organism],
        resolved_params=bound({"fold_change": StringValue(value="2")}),
    )


def leaf(criterion_id: str) -> StructureNode:
    return StructureNode(kind="leaf", criterion_id=criterion_id)


def signal_peptides(criterion_id: str, organism: str) -> Criterion:
    return Criterion(
        id=criterion_id,
        text=f"{organism} genes that have a predicted signal peptide",
        search_name="GenesWithSignalPeptide",
        record_class="transcript",
        role="seed",
        organism_param="organism",
        resolved_params=bound({"organism": MultiPickValue(values=[organism])}),
    )


def intersected(first: Criterion, second: Criterion) -> OperationalSpec:
    return OperationalSpec(
        criteria=[first, second],
        structure=SpecStructure(
            root=StructureNode(
                kind="combine",
                operator=CombineOp.INTERSECT,
                inputs=[leaf(first.id), leaf(second.id)],
            )
        ),
    )


def reach() -> OrthologyReach:
    return OrthologyReach(taxa=NAMES_ONLY, sheet=_SHEET)
