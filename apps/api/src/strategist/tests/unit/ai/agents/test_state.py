"""``AgentToolState``: the discovery registry, the params a criterion bound, and
the entries each lookup matched."""

from __future__ import annotations

from veupathdb.domain.parameters import (
    PhrasingMatch,
    VocabLookup,
)

from strategist.ai.agents.lookup_record import LookupRecord
from strategist.ai.agents.state import (
    AgentToolState,
    SearchOverview,
)
from strategist.tests._support.param_infos import sheet_of
from strategist.tests._support.recorded_searches import suite_search


def test_a_search_overview_carries_no_selection_verdict() -> None:
    """No field records a verdict on a search: nothing writes one."""
    absent = {
        "selection_status",
        "rationale",
        "selection_reason",
        "confidence",
        "param_hints",
        "decided",
    }
    assert absent.isdisjoint(SearchOverview.model_fields)
    assert not hasattr(AgentToolState, "decided_search_names")
    assert not hasattr(AgentToolState, "selected_search_names")


def _matched(term: str, values: list[str]) -> VocabLookup:
    return VocabLookup(
        terms=[term],
        matches=[
            PhrasingMatch(term=term, phrasing=term, reach="phrase", values=values)
        ],
    )


def test_the_lookups_of_one_parameter_hold_every_entry_they_matched() -> None:
    st = AgentToolState()

    st.record_lookup(
        "GenesByInterproDomain", "domain_typeahead", _matched("OBP", ["PF01395"]), ()
    )
    st.record_lookup(
        "GenesByInterproDomain",
        "domain_typeahead",
        _matched("PBP/GOBP", ["PF22651"]),
        (),
    )
    st.record_lookup(
        "GenesByInterproDomain", "domain_typeahead", VocabLookup(terms=["x"]), ()
    )

    assert st.looked_up == {
        ("GenesByInterproDomain", "domain_typeahead"): LookupRecord(
            matched={"PF01395": "OBP", "PF22651": "PBP/GOBP"}
        )
    }


def test_a_parameter_read_as_site_set_this_pass_is_set_by_the_site() -> None:
    state = AgentToolState()
    state.record_read(
        "GenesByText",
        sheet_of(list(suite_search("search_genes_by_text").parameters or [])),
    )

    assert (
        state.sets_the_site("GenesByText", "document_type"),
        state.sets_the_site("GenesByText", "text_expression"),
        state.sets_the_site("GenesByLocation", "document_type"),
    ) == (True, False, False)
