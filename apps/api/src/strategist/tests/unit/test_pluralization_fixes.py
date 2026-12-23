"""Regression tests for regular-noun pluralization across tools and domain words."""

from __future__ import annotations

from strategist.ai.lead.reply_claims import counts_named_as
from strategist.ai.tools.standalone.memory_tools import recalled_return
from strategist.domain.count_words import counted, counted_in
from strategist.domain.zero_combine import ZeroCombineCaveat
from strategist.services.audit.progress import plural as audit_plural
from strategist.services.eda.gene_subset import _counted as subset_counted
from strategist.services.experiment.column_tally import tally_title
from strategist.tests._support.run_context import lead_run_context
from strategist.tests.unit.ai.tools.conftest import summary_chunks


def test_memory_recalled_return_pluralizes_memory() -> None:
    empty = recalled_return(lead_run_context(tool_call_id="c1"), [])
    [chunk] = summary_chunks(list(empty.metadata or []))
    assert chunk.data["result"] == "No matching memories"
    assert chunk.data["status"] == "ok"


def test_domain_and_service_pluralizers_handle_y_and_ch() -> None:
    assert counted(0, "memory") == "0 memories"
    assert counted(1, "memory") == "1 memory"
    assert counted(2, "search") == "2 searches"
    assert counted(2, "pathway") == "2 pathways"
    assert counted_in("study") == "studies"
    assert counted_in("pathway") == "pathways"

    caveat = ZeroCombineCaveat(
        operator="INTERSECT",
        inside="A",
        inside_count=2,
        outside="B",
        outside_count=3,
        all_among=False,
        noun="entity",
    )
    assert "0 entities:" in caveat.sentence
    assert "2 entities" in caveat.sentence

    assert tally_title("study", "organism", "organism", None) == "Studies by organism"
    assert audit_plural(2, "query") == "2 queries"
    assert subset_counted(2, "comparison") == "2 comparisons"
    assert subset_counted(2, "study") == "2 studies"


def test_counts_named_as_matches_ies_and_es_plurals() -> None:
    assert counts_named_as(
        "Found 12 studies across 3 pathways", "study", instead_of="gene"
    ) == [12]
    assert counts_named_as(
        "Found 4 searches returning 9 entities", "search", instead_of="study"
    ) == [4]
