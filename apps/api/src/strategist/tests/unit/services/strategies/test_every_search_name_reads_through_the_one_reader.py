from __future__ import annotations

from veupathdb.wdk import WDKSearch, WDKSearchResponse

from strategist.ai.agents.state import AgentToolState
from strategist.ai.tools.standalone._catalog_models import register_search
from strategist.services.strategies.organism_elsewhere import reach_sentence
from strategist.services.strategies.record_classes import record_classes_of
from strategist.services.strategies.user_dataset_searches import (
    OwnedUpload,
    offers_for,
)
from strategist.tests._support.qa_recording import client_recording
from strategist.tests.unit.services.strategies.test_a_user_dataset_search_reads_the_researchers_upload import (
    _searches,
)

_MARKED = "Transform by <i>Orthology</i>"
_PLAIN = "Transform by Orthology"


def _orthologs() -> WDKSearch:
    return WDKSearchResponse.model_validate(
        client_recording("search_genes_by_orthologs").json_body()
    ).search_data


def _marked(search: WDKSearch, display_name: str = _MARKED) -> WDKSearch:
    return search.model_copy(update={"display_name": display_name})


def test_the_discovery_gate_names_a_search_in_plain_text() -> None:
    state = AgentToolState()
    search = _marked(_orthologs())

    register_search(state, search, "transcript")

    overview = state.get_overview(search.url_segment)
    assert overview is not None
    assert overview.display_name == _PLAIN


def test_the_discovery_gate_names_an_unnamed_search_by_its_url_segment() -> None:
    state = AgentToolState()
    search = _marked(_orthologs(), "<b></b>")

    register_search(state, search, "transcript")

    overview = state.get_overview(search.url_segment)
    assert overview is not None
    assert overview.display_name == search.url_segment


def test_the_reach_sentence_names_the_search_in_plain_text() -> None:
    search = _marked(_orthologs())

    sentence = reach_sentence(search, "organism", "plasmodb", "Toxoplasma gondii ME49")

    assert sentence.startswith(f"{_PLAIN} on plasmodb reaches ")


def test_the_record_classes_name_the_search_in_plain_text() -> None:
    search = _marked(_orthologs())

    assert record_classes_of(search, "transcript").display_name == _PLAIN


def test_an_upload_offer_names_its_search_in_plain_text() -> None:
    search = _marked(_searches("plasmodb")["GenesByUserDatasetGeneList"])
    upload = OwnedUpload(vdi_id="8c888994pI014", name="list", type_name="genelist")

    [offer] = offers_for(search, [upload])

    assert offer.search_display_name == _PLAIN
