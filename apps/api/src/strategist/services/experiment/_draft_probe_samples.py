"""Attribute selection and sample-record formatting for draft search probes."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from veupathdb import strip_html_tags
from veupathdb.wdk import WDKAttributeField, WDKRecordInstance
from veupathdb_mcp.wdk import extract_pk

from strategist.domain.strategy.draft import DraftSampleRecord
from strategist.services.gene_records.attributes import product_attribute


@dataclass(frozen=True, slots=True)
class SelectedAttributes:
    product: str | None
    gene_name: str | None
    organism: str | None
    extras: tuple[str, ...]
    all_valid: tuple[str, ...]


def select_attributes(
    record_type: str,
    declared: Mapping[str, WDKAttributeField],
    extra_columns: Sequence[str],
) -> SelectedAttributes:
    prod_candidate = product_attribute(record_type)
    prod_attr = (
        prod_candidate
        if prod_candidate and prod_candidate in declared
        else ("product" if "product" in declared else None)
    )
    name_attr = (
        "gene_name"
        if "gene_name" in declared
        else ("name" if "name" in declared else None)
    )
    org_attr = (
        "organism_full"
        if "organism_full" in declared
        else ("organism" if "organism" in declared else None)
    )
    base = [attr for attr in (prod_attr, name_attr, org_attr) if attr is not None]
    extras = tuple(
        col
        for col in dict.fromkeys(extra_columns)
        if col in declared and col not in base
    )
    return SelectedAttributes(
        product=prod_attr,
        gene_name=name_attr,
        organism=org_attr,
        extras=extras,
        all_valid=(*base, *extras),
    )


def _clean_text(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = strip_html_tags(value).strip()
    return cleaned or None


def _sample_record(
    gene_id: str, record: WDKRecordInstance, attrs: SelectedAttributes
) -> DraftSampleRecord:
    extra = {
        col: cleaned
        for col in attrs.extras
        if (cleaned := _clean_text(record.attribute_text(col))) is not None
    }
    return DraftSampleRecord(
        gene_id=gene_id,
        gene_name=_clean_text(
            None if attrs.gene_name is None else record.attribute_text(attrs.gene_name)
        ),
        product=_clean_text(
            None if attrs.product is None else record.attribute_text(attrs.product)
        ),
        organism=_clean_text(
            None if attrs.organism is None else record.attribute_text(attrs.organism)
        ),
        extra=extra,
    )


def dedup_samples(
    records: Sequence[WDKRecordInstance],
    attrs: SelectedAttributes,
    *,
    limit: int,
) -> list[DraftSampleRecord]:
    by_id: dict[str, DraftSampleRecord] = {}
    for record in records:
        gene_id = extract_pk(record)
        if not gene_id or gene_id in by_id:
            continue
        by_id[gene_id] = _sample_record(gene_id, record, attrs)
        if len(by_id) >= limit:
            break
    return list(by_id.values())
