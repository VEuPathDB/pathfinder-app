"""A typeahead pick binds no entry the site labels obsolete unless the reader
read the request as asking for obsolete terms."""

from __future__ import annotations

import pytest
from pydantic import TypeAdapter
from pydantic_ai import ModelRetry
from veupathdb.domain.parameters import MultiPickValue, PhrasingMatch, VocabLookup
from veupathdb.wdk import WDKParameter, WDKSearch

from strategist.ai.agents.state import AgentToolState
from strategist.ai.tools.standalone._frame_lookups import pick_problems
from strategist.ai.tools.standalone._frame_proposals import CriterionCall
from strategist.platform.refusals import refuse_problems
from strategist.tests._support.param_infos import sheet_of

_GO = "GenesByGoTerm"
_PARAM = "go_typeahead"
_VOCABULARY = [
    ("GO:0006955", "GO:0006955 : immune response : 3"),
    ("GO:0002250", "GO:0002250 : adaptive immune response : 4"),
    ("GO:0002218", "GO:0002218 : activation of innate immune response : 4"),
    ("GO:0006486", "GO:0006486 : obsolete protein glycosylation : 0"),
    ("GO:0018279", "GO:0018279 : obsolete protein N-linked glycosylation : 0"),
    ("GO:0006487", "GO:0006487 : protein N-linked glycosylation : 7"),
    ("GO:0006493", "GO:0006493 : protein O-linked glycosylation : 7"),
    ("GO:0009100", "GO:0009100 : obsolete glycoprotein metabolic process : 0"),
]
_GO_TYPEAHEAD: WDKParameter = TypeAdapter(WDKParameter).validate_python(
    {
        "name": _PARAM,
        "displayName": "GO Term or GO ID",
        "type": "multi-pick-vocabulary",
        "displayType": "typeAhead",
        "minSelectedCount": 1,
        "maxSelectedCount": -1,
        "isVisible": True,
        "isReadOnly": False,
        "allowEmptyValue": False,
        "initialDisplayValue": "[]",
        "dependentParams": [],
        "group": "empty",
        "vocabulary": [[value, display, None] for value, display in _VOCABULARY],
    }
)
_DEFINITION = WDKSearch(url_segment=_GO, parameters=[_GO_TYPEAHEAD])
_INFOS = sheet_of([_GO_TYPEAHEAD])
_IMMUNE = ["GO:0006955", "GO:0002250", "GO:0002218"]
_GLYCOSYLATION = ["GO:0006486", "GO:0018279", "GO:0006487", "GO:0006493"]


def _state(message: str, term: str, values: list[str]) -> AgentToolState:
    state = AgentToolState()
    state.request_messages = [message]
    state.record_lookup(
        _GO,
        _PARAM,
        VocabLookup(
            terms=[term],
            matches=[
                PhrasingMatch(term=term, phrasing=term, reach="phrase", values=values)
            ],
        ),
        (),
    )
    return state


def _bind(state: AgentToolState, text: str, picks: list[str]) -> list[str]:
    """The picks the call binds; a refusal raises instead."""
    call = CriterionCall(
        criterion_id="c_go", search_name=_GO, text=text, params={}
    ).with_values({_PARAM: MultiPickValue(values=picks)})
    refuse_problems(pick_problems(state, _DEFINITION, call, _INFOS))
    return picks


def _immune(picks: list[str], message: str = "Genes for immune response.") -> list[str]:
    return _bind(_state(message, "immune response", _IMMUNE), "immune response", picks)


_NARROWER_REFUSED = (
    f"{_PARAM} (GO Term or GO ID) on {_GO} holds ['GO:0002250'], which the "
    "lookup of 'immune response' matched beside GO:0006955 "
    "('GO:0006955 : immune response : 3'), the entry whose label is that term. "
    "Bind the exact entry alone; the others state a narrower or related "
    "question, unless the request names them."
)


def _glycosylation(picks: list[str], message: str) -> list[str]:
    state = _state(message, "protein glycosylation", _GLYCOSYLATION)
    return _bind(state, "protein glycosylation", picks)


def test_an_obsolete_pick_is_refused_with_the_current_entries() -> None:
    with pytest.raises(ModelRetry) as refused:
        _glycosylation(["GO:0006486", "GO:0018279"], "Protein glycosylation genes.")

    assert refused.value.message == (
        f"{_PARAM} (GO Term or GO ID) on {_GO} holds ['GO:0006486', 'GO:0018279'], "
        "which the site labels obsolete, and the request asks for no obsolete term. "
        "The lookup of 'protein glycosylation' matched these current entries: "
        "GO:0006487 ('GO:0006487 : protein N-linked glycosylation : 7'), "
        "GO:0006493 ('GO:0006493 : protein O-linked glycosylation : 7'). Bind "
        "current entries, or ask the researcher which one they mean. Nothing was "
        "recorded."
    )


def test_an_obsolete_pick_with_no_current_match_says_so() -> None:
    state = _state("Glycoprotein genes.", "glycoprotein", ["GO:0009100"])

    with pytest.raises(ModelRetry) as refused:
        _bind(state, "glycoprotein", ["GO:0009100"])

    assert "The lookup of 'glycoprotein' matched no current entry." in (
        refused.value.message
    )


def test_an_obsolete_pick_binds_when_the_reader_read_obsolete_terms_wanted() -> None:
    state = _state("Glycosylation genes.", "protein glycosylation", _GLYCOSYLATION)
    state.wants_obsolete_terms = True

    assert _bind(state, "protein glycosylation", ["GO:0006486"]) == ["GO:0006486"]


def test_the_word_obsolete_the_reader_did_not_read_as_wanted_binds_nothing() -> None:
    with pytest.raises(ModelRetry):
        _glycosylation(["GO:0006486"], "Genes under the obsolete glycosylation terms.")


def test_a_current_pick_binds() -> None:
    assert _glycosylation(
        ["GO:0006487", "GO:0006493"], "Protein glycosylation genes."
    ) == ["GO:0006487", "GO:0006493"]
