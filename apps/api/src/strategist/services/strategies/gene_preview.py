from __future__ import annotations

from typing import Final

from veupathdb import strip_html_tags
from veupathdb.errors import VEuPathDBError
from veupathdb.wdk import WDKRecordInstance, get_strategy_api
from veupathdb_mcp.wdk import view_filters_for

from strategist.domain.gene_preview import PREVIEW_ROWS, GenePreview, PreviewGene
from strategist.domain.strategy.session import StrategySession
from strategist.domain.unread import Unread
from strategist.services.gene_records.attributes import product_attribute
from strategist.services.gene_sets.step_genes import extract_gene_id
from strategist.services.site_errors import site_words
from strategist.services.strategies.result_list import live_result_list_url

_ORGANISM: Final = "organism"


def _text(record: WDKRecordInstance, name: str | None) -> str:
    text = None if name is None else record.attribute_text(name)
    return "" if text is None else strip_html_tags(text)


def _gene(record: WDKRecordInstance, product: str | None) -> PreviewGene:
    return PreviewGene(
        record_id=extract_gene_id(record) or record.display_name,
        product=_text(record, product),
        organism=_text(record, _ORGANISM),
    )


async def read_gene_preview(session: StrategySession) -> GenePreview | None:
    graph = session.get_graph(None)
    sync = session.sync_state
    url = live_result_list_url(session.site_id, sync)
    root = None if sync is None else sync.wdk_root_step_id
    if graph is None or not graph.steps or url is None or root is None:
        return None
    record_type = graph.record_type or ""
    product = product_attribute(record_type)
    try:
        answer = await get_strategy_api(session.site_id).get_step_records(
            root,
            attributes=None if product is None else [product, _ORGANISM],
            pagination={"offset": 0, "numRecords": PREVIEW_ROWS},
            view_filters=view_filters_for(record_type),
        )
    except (VEuPathDBError, OSError) as error:
        return GenePreview(url=url, not_read=Unread(reason=site_words(error)))
    return GenePreview(
        url=url,
        genes=tuple(_gene(record, product) for record in answer.records),
    )


__all__ = ["read_gene_preview"]
