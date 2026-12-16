from __future__ import annotations

from collections.abc import Mapping
from typing import Self

from pydantic import ConfigDict, Field, model_validator
from veupathdb.domain.strategy import CombineOp
from veupathdb.model import CamelModel
from veupathdb.wdk import WDKSearch
from veupathdb_mcp.catalog import (
    format_param_info_typed,
    organism_parameter_of,
    read_search_definition,
)

from strategist.domain.eda_parts import VolcanoCut
from strategist.domain.refusal import Check, Problems, RefusalKey
from strategist.domain.search_names import search_display_name
from strategist.domain.strategy.operational_spec import (
    AnalysisCut,
    Criterion,
    CriterionRole,
    OperationalSpec,
    SpecStructure,
    StructureNode,
)
from strategist.domain.strategy.ranking import gene_scores
from strategist.domain.strategy.reading_plan import (
    combined_ids,
    joined_to_the_strategy,
    reading_label,
    reading_roles,
    reading_shape_refusal,
)
from strategist.domain.strategy.value_binding import bind_values
from strategist.domain.unread import Unread
from strategist.services.experiment import variant_comparison
from strategist.services.experiment.variant_comparison import (
    VariantInput,
    VariantSpec,
    run_variant_search,
)
from strategist.services.strategies.search_sheets import radio_halves


class ReadingTooLargeError(ValueError):
    def __init__(self, label: str, total: int, read: int) -> None:
        self.label = label
        self.total = total
        self.read = read
        super().__init__(
            f"{label} returns {total:,} genes, more than a reading's count reads in "
            f"one read of {read:,} records. Narrow it, for example to one organism."
        )


class ProposedSearch(VariantInput):
    weight: int | None = Field(
        default=None,
        description=(
            "Set on every search of a ranking plan: 1 each, unless the researcher "
            "says one kind of evidence matters more. Leave it out of a filter plan."
        ),
    )


class ProposedAnalysisCut(CamelModel):
    label: str = Field(
        min_length=1,
        description="A short id the structure names the open analysis's genes by.",
    )
    volcano: VolcanoCut | None = Field(
        default=None,
        description=(
            "The cut of the completed run_study_comparison whose genes the plan keeps. "
            "Leave it out for the genes of the analysis's subset."
        ),
    )


class ProposedReadingDraft(CamelModel):
    title: str = Field(
        min_length=3,
        max_length=80,
        description=(
            "A short title of the plan in the researcher's terms. The card and the "
            "Build button show it, and Strategist writes the plan's steps under it."
        ),
    )
    searches: list[ProposedSearch] = Field(
        default_factory=list,
        description=(
            "Each catalog search of the plan with its parameter values. Its "
            "label is a short id the structure names it by. In a ranking "
            "plan each search carries a weight, and a gene scores the sum of "
            "the weights of the searches that find it. A search that reads a "
            "study analysis document is never named here."
        ),
    )
    analysis_cut: ProposedAnalysisCut | None = Field(
        default=None,
        description=(
            "The genes of the conversation's open study analysis as one search of the "
            "plan. Strategist writes that search from the analysis. Name it in "
            "structure by its label."
        ),
    )
    structure: StructureNode | None = Field(
        default=None,
        description=(
            "How the searches combine: leaves name a search by its label, and a "
            'combine is {"kind": "combine", "operator": "INTERSECT" | "UNION" | '
            '"MINUS", "inputs": [<left>, <right>]}. Leave it out for one search, '
            "and for a ranking plan, which is the UNION of its searches."
        ),
    )
    also: str = Field(
        default="",
        description=(
            "What Build adds that these searches cannot state, in words: a map to "
            "orthologs, a saved strategy. Empty when the plan is the searches "
            "alone."
        ),
    )
    onto_strategy: CombineOp | None = Field(
        default=None,
        description=(
            "INTERSECT, UNION or MINUS to build the plan onto the thread's current "
            "strategy: the strategy's result is the left input and the plan's "
            "searches, combined by structure, the right. Leave it out for a plan "
            "that stands alone."
        ),
    )


def _labels(draft: ProposedReadingDraft) -> list[str]:
    cut = draft.analysis_cut
    return [search.label for search in draft.searches] + (
        [] if cut is None else [cut.label]
    )


def _root(names: list[str], structure: StructureNode | None) -> StructureNode:
    if structure is not None:
        return structure
    leaves = [StructureNode(kind="leaf", criterion_id=name) for name in names]
    if len(leaves) == 1:
        return leaves[0]
    return StructureNode(kind="combine", operator=CombineOp.UNION, inputs=leaves)


def _shape_problem(draft: ProposedReadingDraft) -> str | None:
    names = _labels(draft)
    if not names:
        return "A proposal names one search or the analysis cut at least."
    if len(set(names)) < len(names):
        return f"Each search of a proposal has its own label; these repeat: {names}."
    weighted = any(search.weight is not None for search in draft.searches)
    if weighted and draft.analysis_cut is not None:
        return (
            "A ranking plan scores each gene by the weights of its searches, and "
            "the analysis cut carries no weight. Leave out the weights or the "
            "analysis cut."
        )
    if weighted and draft.onto_strategy is not None:
        return (
            "A ranking plan scores each gene by the weights of its own searches, and "
            "the strategy's genes carry no weight, so a ranking plan does not build "
            "onto the strategy. Leave out the weights or onto_strategy."
        )
    if draft.structure is None and len(names) > 1 and not weighted:
        return f"A proposal states how its {len(names)} searches combine in structure."
    return reading_shape_refusal(
        _root(names, draft.structure),
        names,
        onto=draft.onto_strategy,
        cut=None if draft.analysis_cut is None else draft.analysis_cut.label,
    )


class ProposedReading(ProposedReadingDraft):
    @model_validator(mode="after")
    def _one_plan(self) -> Self:
        said = _shape_problem(self)
        if said is not None:
            raise ValueError(said)
        return self

    @property
    def weights(self) -> dict[str, int]:
        return {s.label: s.weight for s in self.searches if s.weight is not None}

    @property
    def root(self) -> StructureNode:
        return _root(_labels(self), self.structure)

    @property
    def cut_alone(self) -> bool:
        return self.analysis_cut is not None and not self.searches


def drafted(draft: ProposedReadingDraft) -> ProposedReading | Problems:
    said = _shape_problem(draft)
    if said is not None:
        key = RefusalKey(check=Check.PROPOSAL_SHAPE, criterion=draft.title)
        return Problems.one(key, said)
    return ProposedReading.model_validate(draft.model_dump(by_alias=True))


class MintedCut(CamelModel):
    search: VariantSpec
    cut: AnalysisCut
    shown: str


class CountedReading(CamelModel):
    label: str
    gene_count: int | None
    spec: OperationalSpec
    not_counted: str = ""
    scores: dict[int, int] = Field(default_factory=dict)


type _RecordKey = tuple[str, ...]


def _genes(keys: frozenset[_RecordKey]) -> set[str]:
    return {key[0] for key in keys if key}


async def _ids(site_id: str, spec: VariantSpec) -> frozenset[_RecordKey]:
    answer = await run_variant_search(site_id, spec, every_transcript=True)
    if len(answer.records) >= variant_comparison.READ_CAP:
        raise ReadingTooLargeError(
            spec.label, answer.meta.records_returned(), variant_comparison.READ_CAP
        )
    return frozenset(
        tuple(part.value for part in record.id) for record in answer.records
    )


def _criterion(
    spec: VariantSpec,
    definition: WDKSearch,
    role: CriterionRole,
    weight: int | None,
    *,
    organism: str | None,
) -> Criterion:
    sheet = [
        info
        for info in format_param_info_typed(
            definition.parameters or [], organism=organism
        )
        if info.bindable
    ]
    return Criterion(
        id=spec.label,
        text=spec.label,
        search_name=spec.search_name,
        search_display_name=search_display_name(definition),
        record_class=spec.record_type,
        role=role,
        organism_param=next((i.name for i in sheet if i.organism_param), None),
        radio_pairs=radio_halves(definition),
        resolved_params=bind_values(spec.parameters, "card", sheet),
        weight=weight,
    )


class StrategyJoin(CamelModel):
    model_config = ConfigDict(frozen=True)

    operator: CombineOp
    genes: frozenset[str] | Unread

    @property
    def unread(self) -> str | None:
        match self.genes:
            case Unread(reason=reason):
                return reason
            case _:
                return None

    def joined(self, plan: set[str]) -> set[str]:
        match self.genes:
            case Unread(reason=reason):
                raise ValueError(reason)
            case strategy:
                return set(
                    joined_to_the_strategy(self.operator, strategy, frozenset(plan))
                )


async def _count(
    site_id: str,
    searches: list[VariantSpec],
    root: StructureNode,
    weights: Mapping[str, int],
    join: StrategyJoin | None,
) -> tuple[int | None, dict[int, int], str]:
    unread = None if join is None else join.unread
    if unread is not None:
        return None, {}, unread
    try:
        ids = {spec.label: await _ids(site_id, spec) for spec in searches}
    except ReadingTooLargeError as too_large:
        return None, {}, str(too_large)
    kept = _genes(combined_ids(root, ids))
    if join is not None:
        kept = join.joined(kept)
    held = {label: _genes(keys) for label, keys in ids.items()}
    scores = gene_scores(held, weights, kept) if weights else {}
    return len(kept), scores, ""


async def reading_spec(
    site_id: str,
    searches: list[VariantSpec],
    root: StructureNode,
    weights: Mapping[str, int],
    onto: CombineOp | None,
    minted: MintedCut | None,
) -> OperationalSpec:
    roles = reading_roles(root)
    criteria = []
    for search in [*searches, *([] if minted is None else [minted.search])]:
        definition = await read_search_definition(
            site_id, search.record_type, search.search_name
        )
        organism = await organism_parameter_of(site_id, definition.parameters or [])
        criterion = _criterion(
            search,
            definition,
            roles[search.label],
            weights.get(search.label),
            organism=organism,
        )
        if minted is not None and search.label == minted.search.label:
            criterion = criterion.model_copy(
                update={"text": minted.shown, "analysis_cut": minted.cut}
            )
        criteria.append(criterion)
    spec = OperationalSpec(criteria=criteria, structure=SpecStructure(root=root))
    return spec.model_copy(update={"goal": reading_label(spec, onto)})


async def count_reading(
    site_id: str,
    searches: list[VariantSpec],
    root: StructureNode,
    weights: Mapping[str, int],
    spec: OperationalSpec,
    join: StrategyJoin | None,
) -> CountedReading:
    gene_count, scores, not_counted = await _count(
        site_id, searches, root, weights, join
    )
    return CountedReading(
        label=spec.goal,
        gene_count=gene_count,
        spec=spec,
        not_counted=not_counted,
        scores=scores,
    )


__all__ = [
    "CountedReading",
    "MintedCut",
    "ProposedAnalysisCut",
    "ProposedReading",
    "ProposedReadingDraft",
    "ProposedSearch",
    "StrategyJoin",
    "count_reading",
    "drafted",
    "reading_spec",
]
