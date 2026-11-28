"""A text term the requirements ask for as an exact phrase is quoted."""

from __future__ import annotations

import pytest
from pydantic_ai import ModelRetry
from veupathdb.domain.parameters import MultiPickValue, StringValue

from strategist.ai.agents.state import AgentToolState
from strategist.ai.tools.standalone._frame_proposals import CriterionCall
from strategist.ai.tools.standalone._frame_stated import word_problems
from strategist.domain.strategy.constraints import Constraint
from strategist.platform.refusals import refuse_problems
from strategist.tests._support.exact_phrase import phrase_requirement
from strategist.tests._support.param_infos import sheet_of
from strategist.tests._support.recorded_searches import suite_search

_TEXT = suite_search("search_genes_by_text")
_INFOS = sheet_of(_TEXT.parameters or [])
_PHRASE = "polar tube protein"


def _bind(requirements: list[Constraint], term: str) -> str:
    call = CriterionCall(
        criterion_id="c_text",
        search_name="GenesByText",
        text="polar tube protein in the product field",
        params={},
    ).with_values(
        {
            "text_expression": StringValue(value=term),
            "text_fields": MultiPickValue(values=["product"]),
        }
    )
    refuse_problems(
        word_problems(
            _TEXT,
            call,
            _INFOS,
            AgentToolState(
                request_messages=["Polar tube protein."],
                stated_requirements=requirements,
            ),
        )
    )
    return term


@pytest.mark.parametrize("term", [_PHRASE, "Polar  Tube protein OR spore wall"])
def test_an_unquoted_term_holding_the_exact_phrase_is_refused(term: str) -> None:
    with pytest.raises(ModelRetry) as refused:
        _bind([phrase_requirement(_PHRASE)], term)

    assert refused.value.message.startswith(
        "text_expression on GenesByText: the request asks for the exact phrase "
        "'polar tube protein', so the term is quoted: "
    )


def test_the_refusal_names_the_quoted_term() -> None:
    with pytest.raises(ModelRetry) as refused:
        _bind([phrase_requirement(_PHRASE)], _PHRASE)

    assert refused.value.message == (
        "text_expression on GenesByText: the request asks for the exact phrase "
        "'polar tube protein', so the term is quoted: \"polar tube protein\"; an "
        "unquoted term matches any of its words. Nothing was recorded."
    )


def test_the_quoted_term_binds() -> None:
    quoted = '"polar tube protein"'

    assert _bind([phrase_requirement(_PHRASE)], quoted) == quoted


@pytest.mark.parametrize(
    "requirements",
    [[], [phrase_requirement(_PHRASE, exact=False)], [phrase_requirement("spore")]],
)
def test_an_unquoted_term_binds_when_no_requirement_asks_for_its_phrase(
    requirements: list[Constraint],
) -> None:
    assert _bind(requirements, _PHRASE) == _PHRASE
