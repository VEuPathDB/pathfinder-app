"""Exploratory variant comparison - run N search-config variants and compare
their result gene sets WITHOUT control sets or scoring.

This is the conversational, no-controls counterpart to the scored comparison:
the user wants to "try both" / sweep a parameter / ablate a
step and SEE how the results differ (sizes, overlap, distinguishing genes),
then judge for themselves. Each variant runs via WDK's anonymous report
endpoint (``run_search_report``) - no step/strategy is created, so the user's
workspace is untouched and variants run in parallel.
"""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from itertools import combinations
from typing import Self

import httpx
from assistant_core.graph.tool_summary import count_noun
from assistant_core.platform.pydantic_base import CamelModel, computed
from assistant_core.platform.types import JSONObject
from pydantic import Field, JsonValue, model_validator
from veupathdb import strip_html_tags
from veupathdb.domain.parameters import (
    ParamValue,
    to_wire,
    wire_map,
)
from veupathdb.domain.strategy import StrategyAst, walk
from veupathdb.errors import VEuPathDBError, WDKError
from veupathdb.wdk import (
    WDKAnswer,
    WDKRecordInstance,
    WDKSearchConfig,
    get_wdk_client,
)
from veupathdb_mcp.catalog import (
    ParameterInfo,
    ResolveContext,
    format_param_info_typed,
    organism_parameter_of,
    phyletic_values_required,
    read_search_definition,
    wdk_fetch_at,
)
from veupathdb_mcp.wdk import (
    compute_plan_step_counts,
    extract_pk,
    view_filters_for,
)

from strategist.domain.comparison_facts import (
    ComparedVariant,
    ComparisonFact,
    differs_lines,
)
from strategist.domain.count_words import counted
from strategist.services.gene_records.attributes import product_attribute

_CONCURRENCY = 4
READ_CAP = 50_000
_SAMPLE_UNIQUE = 8


class VariantInput(CamelModel):
    """One variant as a caller names it: a search and its parameter values,
    each in the shape its parameter's statedSchema gives, and the multi-pick
    parameters it runs at every entry of their vocabulary."""

    label: str
    search_name: str
    parameters: dict[str, JsonValue]
    every_entry_of: list[str] = Field(default_factory=list)


class VariantSpec(CamelModel):
    """One variant to run, under the record type the site lists its search under."""

    label: str
    search_name: str
    search_display_name: str | None = None
    parameters: dict[str, ParamValue]
    record_type: str
    display_names: dict[str, str] = Field(default_factory=dict)

    def shown_name(self, name: str) -> str:
        return self.display_names.get(name, name)


class PairwiseOverlap(CamelModel):
    a: str
    b: str
    shared: int
    shared_at_least: bool = False
    jaccard: float | None

    @model_validator(mode="after")
    def _a_partial_read_has_no_jaccard(self) -> Self:
        if (self.jaccard is None) != self.shared_at_least:
            msg = (
                f"the overlap of {self.a!r} and {self.b!r} holds jaccard {self.jaccard}"
            )
            raise ValueError(msg)
        return self

    @computed
    def text(self) -> str:
        if self.jaccard is None:
            return f"at least {self.shared:,} shared"
        return f"{self.shared:,} shared, Jaccard {self.jaccard:.2f}"


class UniqueGene(CamelModel):
    """One gene only this variant returns, with the product its record names."""

    gene_id: str
    product: str | None = None


class VariantResult(CamelModel):
    label: str
    search_name: str
    gene_count: int
    read_to_cap: bool = False
    unique_count: int | None
    sample_unique_genes: list[UniqueGene]
    error: str | None = None
    # The strategy's result with this variant in place of the one step that
    # runs its search; None when no single step runs it.
    result_count: int | None = None
    # The wire value of each parameter whose value differs between the
    # variants, by the parameter's display name.
    differs_by: dict[str, str] = Field(default_factory=dict)

    @computed
    def differs_lines(self) -> list[str]:
        return differs_lines(self.differs_by)

    @computed
    def unique_at_least(self) -> bool:
        return self.read_to_cap and self.unique_count is not None


class VariantComparison(CamelModel):
    variants: list[VariantResult]
    overlaps: list[PairwiseOverlap]
    # The root step each ``result_count`` counts; None when none was counted.
    result_step_id: str | None = None

    @computed
    def read_cap(self) -> int | None:
        return READ_CAP if any(v.read_to_cap for v in self.variants) else None

    @computed
    def caption(self) -> str:
        largest = max((v.gene_count for v in self.variants), default=0)
        return (
            f"{counted(len(self.variants), 'variant')}, "
            f"{counted(largest, 'gene')} in the largest"
        )

    @model_validator(mode="after")
    def _no_unique_genes_beside_a_partial_read(self) -> Self:
        for variant in self.variants:
            beside = any(
                other.read_to_cap for other in self.variants if other is not variant
            )
            if beside and (variant.unique_count, variant.sample_unique_genes) != (
                None,
                [],
            ):
                msg = f"{variant.label!r} names unique genes beside a partial read"
                raise ValueError(msg)
        return self

    def line(self) -> str:
        counted = ", ".join(
            f"{v.label} did not run"
            if v.error is not None
            else f"{v.label} {count_noun(v.gene_count, 'gene')}"
            for v in self.variants
        )
        return f"{len(self.variants)} variants: {counted}"

    def fact(self) -> ComparisonFact:
        """The counts of the variants that ran."""
        return ComparisonFact(
            variants=[
                ComparedVariant(
                    label=v.label,
                    gene_count=v.gene_count,
                    result_count=v.result_count,
                    differs_by=v.differs_by,
                )
                for v in self.variants
                if v.error is None
            ],
        )


async def search_parameters(
    site_id: str, record_type: str, search_name: str, context: dict[str, str]
) -> list[ParameterInfo]:
    """The parameters the site's search takes, each with the vocabulary the
    parent values in ``context`` give it."""
    declarations = await wdk_fetch_at(site_id, record_type, search_name)(context)
    return format_param_info_typed(
        declarations, organism=await organism_parameter_of(site_id, declarations)
    )


async def phyletic_values(
    about: ResolveContext,
    record_type: str,
    search_name: str,
    values: dict[str, ParamValue],
) -> dict[str, ParamValue]:
    """The pattern and the two species lists of an orthology profile search,
    as a write of the search derives them from ``values``. Raises
    ``PhyleticListError`` for lists that select nothing or name no entry, and
    for a species tree that does not read."""
    definition = await read_search_definition(about.site_id, record_type, search_name)
    return await phyletic_values_required(definition.parameters or [], values, about)


def _in_place(ast: StrategyAst, step_id: str, spec: VariantSpec) -> StrategyAst:
    """The strategy with the variant's values set on the step that runs its search."""
    placed = ast.model_copy(deep=True)
    node = next(node for node in walk(placed.root) if node.id == step_id)
    node.parameters = {**node.parameters, **spec.parameters}
    return placed


async def _result_count(
    site_id: str, ast: StrategyAst, step_id: str | None, spec: VariantSpec
) -> int | None:
    if step_id is None:
        return None
    try:
        counts = await compute_plan_step_counts(_in_place(ast, step_id, spec), site_id)
    except VEuPathDBError, httpx.HTTPError:
        return None
    return counts.get(ast.root.id)


async def counted_in_place(
    site_id: str,
    comparison: VariantComparison,
    specs: list[VariantSpec],
    *,
    strategy: StrategyAst,
    steps: dict[str, str],
) -> VariantComparison:
    """The comparison with each variant counted at the strategy's result.

    ``steps`` names, by variant label, the one step that runs its search; a
    variant that failed or has no step keeps no result count.
    """
    ran = {v.label for v in comparison.variants if v.error is None}
    counts = await asyncio.gather(
        *(
            _result_count(
                site_id,
                strategy,
                steps.get(spec.label) if spec.label in ran else None,
                spec,
            )
            for spec in specs
        )
    )
    by_label = dict(zip((spec.label for spec in specs), counts, strict=True))
    return comparison.model_copy(
        update={
            "variants": [
                v.model_copy(update={"result_count": by_label.get(v.label)})
                for v in comparison.variants
            ],
            "result_step_id": strategy.root.id
            if any(c is not None for c in counts)
            else None,
        }
    )


async def run_variant_search(
    site_id: str,
    spec: VariantSpec,
    *,
    attributes: Sequence[str] = (),
    every_transcript: bool = False,
    num_records: int | None = None,
) -> WDKAnswer:
    """One variant's answer, capped at ``num_records`` ids (or ``READ_CAP``).

    A transcript search reports one row per gene, so the cap counts genes.
    """
    limit = READ_CAP if num_records is None else num_records
    client = get_wdk_client(site_id)
    report: JSONObject = {
        "attributes": list(attributes),
        "pagination": {"offset": 0, "numRecords": limit},
    }
    return await client.run_search_report(
        spec.record_type,
        spec.search_name,
        WDKSearchConfig(parameters=wire_map(spec.parameters)),
        report_config=report,
        view_filters=None if every_transcript else view_filters_for(spec.record_type),
    )


def _products(
    records: list[WDKRecordInstance], attribute: str | None
) -> dict[str, str | None]:
    """Each record id with the product its record names, None when unread."""
    return {
        record_id: None
        if attribute is None
        else strip_html_tags(record.attribute_text(attribute)) or None
        for record in records
        if (record_id := extract_pk(record))
    }


async def _run_one(
    site_id: str, spec: VariantSpec, sem: asyncio.Semaphore
) -> tuple[VariantSpec, dict[str, str | None], int, str | None]:
    attribute = product_attribute(spec.record_type)
    try:
        async with sem:
            answer = await run_variant_search(
                site_id, spec, attributes=[] if attribute is None else [attribute]
            )
    except (WDKError, httpx.HTTPError) as exc:
        return spec, {}, 0, str(exc)
    products = _products(answer.records, attribute)
    try:
        total = answer.meta.records_returned()
    except ValueError as exc:
        # A comparison of sizes cannot substitute a number for a missing one.
        return spec, products, 0, str(exc)
    return spec, products, total, None


def _differs_by(specs: list[VariantSpec]) -> list[dict[str, str]]:
    """Each spec's wire value of every parameter whose value differs between
    the specs. A spec that names no value for such a parameter holds no entry."""
    wires = [
        {name: to_wire(value) for name, value in spec.parameters.items()}
        for spec in specs
    ]
    names = dict.fromkeys(name for wire in wires for name in wire)
    differing = [
        name
        for name in names
        if any(
            spec.parameters.get(name) != specs[0].parameters.get(name) for spec in specs
        )
    ]
    return [
        {spec.shown_name(name): wire[name] for name in differing if name in wire}
        for spec, wire in zip(specs, wires, strict=True)
    ]


def _unique(
    found: dict[str, str | None], others: set[str]
) -> tuple[int, list[UniqueGene]]:
    unique = sorted(set(found) - others)
    return len(unique), [
        UniqueGene(gene_id=gene_id, product=found[gene_id])
        for gene_id in unique[:_SAMPLE_UNIQUE]
    ]


def _overlap(
    a: tuple[str, set[str]], b: tuple[str, set[str]], partial: set[str]
) -> PairwiseOverlap:
    (label_a, set_a), (label_b, set_b) = a, b
    shared = len(set_a & set_b)
    union = len(set_a | set_b)
    at_least = bool({label_a, label_b} & partial)
    return PairwiseOverlap(
        a=label_a,
        b=label_b,
        shared=shared,
        shared_at_least=at_least,
        jaccard=None if at_least else round(shared / union, 4) if union else 0.0,
    )


async def run_variant_comparison(
    site_id: str,
    specs: list[VariantSpec],
) -> VariantComparison:
    """Run each variant's search and compare result gene sets.

    ``gene_count`` is the variant's full WDK result count; overlap and
    ``unique_count`` are computed over the retrieved IDs, read up to
    ``READ_CAP``. A shared count with a variant read to the cap is a lower
    bound with no Jaccard, and a unique count beside such a variant is not given.
    """
    sem = asyncio.Semaphore(_CONCURRENCY)
    runs = await asyncio.gather(*(_run_one(site_id, s, sem) for s in specs))

    id_sets = {spec.label: set(found) for spec, found, _, err in runs if err is None}
    partial = {
        spec.label
        for spec, found, total, err in runs
        if err is None and total > len(found)
    }

    variants: list[VariantResult] = []
    for (spec, found, total, err), differs in zip(
        runs, _differs_by(specs), strict=True
    ):
        others = {
            gene
            for label, other_ids in id_sets.items()
            if label != spec.label
            for gene in other_ids
        }
        counted = not partial - {spec.label}
        unique_count, sample = _unique(found, others) if counted else (None, [])
        variants.append(
            VariantResult(
                label=spec.label,
                search_name=spec.search_name,
                gene_count=total,
                read_to_cap=spec.label in partial,
                unique_count=unique_count,
                sample_unique_genes=sample,
                error=err,
                differs_by=differs,
            )
        )

    overlaps = [_overlap(a, b, partial) for a, b in combinations(id_sets.items(), 2)]
    return VariantComparison(variants=variants, overlaps=overlaps)
