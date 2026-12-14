from __future__ import annotations

import pytest
from assistant_core.capabilities.refused_calls import CallRefused
from veupathdb.domain.strategy import StrategyStepNode, flatten_tree
from veupathdb_mcp import records
from veupathdb_mcp.record_fields import ColumnInfo
from veupathdb_mcp.records import (
    RecordColumns,
    SearchTable,
    TableRequest,
    TableRow,
    UnreadableRecordError,
)
from veupathdb_mcp.wdk import StepColumn, StepColumns

from strategist.ai.lead.turn_facts import turn_facts
from strategist.ai.tools.standalone import record_reads
from strategist.ai.tools.standalone.record_reads import (
    StepColumnPage,
    list_columns,
    read_records,
)
from strategist.domain.read_facts import ReadFact, ReadRow
from strategist.domain.record_page import ListedRecord
from strategist.domain.reply_note import linked_records, render_note
from strategist.domain.strategy.session import StrategyGraph, StrategySession
from strategist.domain.turn_facts import TurnFacts
from strategist.services.record_pages import record_page_url
from strategist.services.strategies.sync_state import WDKSyncState
from strategist.tests._support.run_context import lead_run_context
from strategist.tests._support.tool_returns import returned
from strategist.tests.unit.ai.lead.conftest import lead_deps, pipeline_state

GENOMES = TableRequest(
    record_type="organism",
    search_name="GenomeDataTypes",
    columns=["genecount", "busco_genome"],
    contains="falciparum",
)


def _table(site_id: str) -> SearchTable:
    return SearchTable(
        site_id=site_id,
        record_type="organism",
        search_name="GenomeDataTypes",
        search_display_name="Organisms: Genome Info and Stats",
        table=None,
        columns=[],
        total_records=831,
        matched_rows=0,
        rows=[],
        note="",
    )


async def test_a_table_read_runs_on_the_conversations_site_by_default(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked: list[tuple[str, TableRequest]] = []

    async def read(site_id: str, request: TableRequest) -> SearchTable:
        asked.append((site_id, request))
        return _table(site_id)

    monkeypatch.setattr(records, "read_search_table", read)

    result = await read_records(lead_run_context(site_id="plasmodb"), request=GENOMES)

    assert asked == [("plasmodb", GENOMES)]
    assert returned(result, SearchTable).total_records == 831


async def test_a_table_read_may_name_the_portal_from_another_site(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked: list[str] = []

    async def read(site_id: str, request: TableRequest) -> SearchTable:
        del request
        asked.append(site_id)
        return _table(site_id)

    monkeypatch.setattr(records, "read_search_table", read)

    await read_records(
        lead_run_context(site_id="orthomcl"), request=GENOMES, site_id="veupathdb"
    )

    assert asked == ["veupathdb"]


async def test_a_site_this_deployment_does_not_read_is_refused() -> None:
    with pytest.raises(CallRefused, match="not a site this deployment reads"):
        await read_records(lead_run_context(), request=GENOMES, site_id="nosuchdb")


async def test_a_refused_read_is_a_refused_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def refuse(site_id: str, record_type: str) -> RecordColumns:
        msg = f"{site_id} has no record type '{record_type}'. It has: organism."
        raise UnreadableRecordError(msg)

    monkeypatch.setattr(records, "record_columns", refuse)

    with pytest.raises(CallRefused, match="It has: organism"):
        await list_columns(lead_run_context(), record_type="organisms")


def _proteomes() -> SearchTable:
    return SearchTable(
        site_id="orthomcl",
        record_type="helper",
        search_name="ByDefault",
        search_display_name="Taxon Helper",
        table="DataSummary",
        columns=[
            ColumnInfo(name="name", display_name="Name"),
            ColumnInfo(name="sequences", display_name="# Proteins"),
            ColumnInfo(name="groups", display_name="# Ortholog Groups"),
        ],
        total_records=1,
        matched_rows=2,
        rows=[
            TableRow(
                record="helper",
                key=["helper"],
                record_id="helper",
                values={
                    "name": "Plasmodium falciparum 3D7",
                    "sequences": "5318",
                    "groups": "3891",
                },
            ),
            TableRow(
                record="helper",
                key=["helper"],
                record_id="helper",
                values={
                    "name": "Plasmodium falciparum Dd2",
                    "sequences": "5257",
                    "groups": "3880",
                },
            ),
        ],
        note="The search returned 1 record. Showing all 2 rows.",
    )


def _genomes() -> SearchTable:
    return SearchTable(
        site_id="veupathdb",
        record_type="organism",
        search_name="GenomeDataTypes",
        search_display_name="Organisms: Genome Info and Stats",
        table=None,
        columns=[
            ColumnInfo(name="organism_full", display_name="Organism"),
            ColumnInfo(name="genecount", display_name="Genes"),
            ColumnInfo(name="busco_genome", display_name="BUSCO Genomic"),
        ],
        total_records=831,
        matched_rows=1,
        rows=[
            TableRow(
                record="Plasmodium falciparum 3D7",
                key=["NCBITAXON_36329", "PlasmoDB"],
                record_id="NCBITAXON_36329",
                values={
                    "organism_full": "Plasmodium falciparum 3D7",
                    "genecount": "5720",
                    "busco_genome": "C: 98.3%",
                },
            )
        ],
        note="The search returned 831 records. Showing all 1 rows.",
    )


async def test_each_row_of_a_table_is_a_read_the_turn_shows(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def read(site_id: str, request: TableRequest) -> SearchTable:
        del site_id, request
        return _proteomes()

    monkeypatch.setattr(records, "read_search_table", read)
    ctx = lead_run_context(site_id="orthomcl")

    await read_records(ctx, request=GENOMES)

    assert ctx.deps.turn_markers.table_reads == [
        ReadFact(
            title="Taxon Helper",
            rows=[
                ReadRow(
                    label="Rows",
                    value="The search returned 1 record. Showing all 2 rows.",
                )
            ],
        ),
        ReadFact(
            title="Plasmodium falciparum 3D7",
            rows=[
                ReadRow(label="# Proteins", value="5318"),
                ReadRow(label="# Ortholog Groups", value="3891"),
            ],
        ),
        ReadFact(
            title="Plasmodium falciparum Dd2",
            rows=[
                ReadRow(label="# Proteins", value="5257"),
                ReadRow(label="# Ortholog Groups", value="3880"),
            ],
        ),
    ]


async def test_a_row_of_records_is_titled_by_its_record_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def read(site_id: str, request: TableRequest) -> SearchTable:
        del site_id, request
        return _genomes()

    monkeypatch.setattr(records, "read_search_table", read)
    ctx = lead_run_context(site_id="veupathdb")

    await read_records(ctx, request=GENOMES)

    assert ctx.deps.turn_markers.table_reads[1:] == [
        ReadFact(
            title="Plasmodium falciparum 3D7",
            rows=[
                ReadRow(label="Genes", value="5720"),
                ReadRow(label="BUSCO Genomic", value="C: 98.3%"),
            ],
            record=ListedRecord(
                record_id="NCBITAXON_36329",
                url=record_page_url(
                    "veupathdb", "organism", "NCBITAXON_36329/PlasmoDB"
                ),
            ),
        )
    ]


def test_the_facts_beside_the_reply_show_the_rows_a_table_read_returned() -> None:
    deps = lead_deps(pipeline_state("orthomcl"))
    row = ReadFact(
        title="Plasmodium falciparum 3D7",
        rows=[ReadRow(label="# Proteins", value="5318")],
    )
    deps.turn_markers.record_table_read([row])

    assert turn_facts(deps).reads == [row]


def _groups() -> SearchTable:
    return SearchTable(
        site_id="orthomcl",
        record_type="group",
        search_name="GroupsBySequenceIds",
        search_display_name="Groups by protein ids",
        table=None,
        columns=[ColumnInfo(name="number_of_members", display_name="Members")],
        total_records=1,
        matched_rows=1,
        rows=[
            TableRow(
                record="OG9r1_0030398",
                key=["OG9r1_0030398"],
                record_id="OG9r1_0030398",
                values={"number_of_members": "146"},
            )
        ],
        note="The search returned 1 record. Showing all 1 rows.",
    )


async def test_a_row_a_table_read_returned_is_a_record_the_reply_links(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def read(site_id: str, request: TableRequest) -> SearchTable:
        del site_id, request
        return _groups()

    monkeypatch.setattr(records, "read_search_table", read)
    ctx = lead_run_context(site_id="orthomcl")
    await read_records(ctx, request=GENOMES)
    facts = TurnFacts(reads=ctx.deps.turn_markers.table_reads)

    rendered = render_note("It is in group [record:OG9r1_0030398].", facts)

    assert linked_records(rendered) == ["OG9r1_0030398"]
    assert rendered.endswith("/app/record/group/OG9r1_0030398).")


async def test_an_organism_row_is_cited_by_its_key_and_never_its_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def read(site_id: str, request: TableRequest) -> SearchTable:
        del site_id, request
        return _genomes()

    monkeypatch.setattr(records, "read_search_table", read)
    ctx = lead_run_context(site_id="veupathdb")

    await read_records(ctx, request=GENOMES)

    assert [
        (r.title, r.record.record_id, r.record.url.rsplit("/app/", 1)[1])
        for r in ctx.deps.turn_markers.table_reads
        if r.record is not None
    ] == [
        (
            "Plasmodium falciparum 3D7",
            "NCBITAXON_36329",
            "record/organism/NCBITAXON_36329/PlasmoDB",
        )
    ]


def _twenty_groups() -> SearchTable:
    ids = [f"OG9r1_00304{n:02d}" for n in range(20)]
    return SearchTable(
        site_id="orthomcl",
        record_type="group",
        search_name="GroupsBySequenceIds",
        search_display_name="Groups by protein ids",
        table=None,
        columns=[ColumnInfo(name="number_of_members", display_name="Members")],
        total_records=20,
        matched_rows=20,
        rows=[
            TableRow(
                record=g, key=[g], record_id=g, values={"number_of_members": "146"}
            )
            for g in ids
        ],
        note="The search returned 20 records. Showing all 20 rows.",
    )


async def test_a_record_a_table_row_names_is_one_entry_that_carries_its_link(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def read(site_id: str, request: TableRequest) -> SearchTable:
        del site_id, request
        return _twenty_groups()

    monkeypatch.setattr(records, "read_search_table", read)
    ctx = lead_run_context(site_id="orthomcl")

    await read_records(ctx, request=GENOMES)
    facts = turn_facts(ctx.deps)

    linked = [
        (r.title, None if r.record is None else r.record.url.rsplit("/app/", 1)[1])
        for r in facts.reads[1:]
    ]
    assert (len(facts.sources), linked) == (
        0,
        [
            (f"OG9r1_00304{n:02d}", f"record/group/OG9r1_00304{n:02d}")
            for n in range(20)
        ],
    )
    assert linked_records(render_note("[record:OG9r1_0030407]", facts)) == [
        "OG9r1_0030407"
    ]


def test_list_columns_docstring_restricts_record_type_to_non_gene_records() -> None:
    doc = " ".join((list_columns.__doc__ or "").split())

    assert [
        phrase
        for phrase in (
            "non-gene record type such as ``'organism'`` or ``'dataset'``",
            "gene record types like ``'transcript'`` or ``'gene'`` are refused",
            "never pass ``'transcript'`` or ``'gene'``",
        )
        if phrase not in doc
    ] == []
    assert "such as ``'organism'`` or ``'transcript'``" not in doc


async def test_list_columns_does_not_dump_wide_step_when_filter_matches_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session = StrategySession(site_id="plasmodb")
    graph = StrategyGraph("g1", "wide", "plasmodb")
    graph.record_type = "transcript"
    graph.steps = flatten_tree(StrategyStepNode(id="step_a", search_name="GenesByText"))
    graph.recompute_roots()
    session.graph = graph
    session.sync_state = WDKSyncState(wdk_step_ids={"step_a": 555})

    wide_cols = tuple(
        StepColumn(
            name=f"col_{i}",
            display_name=f"Column {i}",
            data_type="STRING",
            countable=True,
        )
        for i in range(150)
    )

    async def fake_columns(site_id: str, step_id: int) -> StepColumns:
        del site_id, step_id
        return StepColumns(
            step_id=555,
            record_type="transcript",
            search_name="GenesByText",
            columns=wide_cols,
        )

    monkeypatch.setattr(record_reads, "countable_columns", fake_columns)
    page = returned(
        await list_columns(
            lead_run_context(site_id="plasmodb", strategy_session=session),
            wdk_step_id=555,
            name="export",
        ),
        StepColumnPage,
    )

    assert (page.total, page.matched, page.columns) == (0, 0, [])
