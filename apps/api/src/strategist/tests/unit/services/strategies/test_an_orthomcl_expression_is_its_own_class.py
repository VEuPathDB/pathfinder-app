"""OrthoMCL's phyletic expression is written to a grammar, so it is never a text
query and never a phrase the researcher must have typed."""

from __future__ import annotations

from veupathdb.domain.parameters import (
    StringValue,
)
from veupathdb_mcp.catalog import ParameterInfo

from strategist.domain.strategy.operational_spec import BoundValue
from strategist.services.strategies.parameter_rules import (
    parameter_class,
    rules_of,
    text_query,
)


def _expression() -> ParameterInfo:
    return ParameterInfo.model_validate(
        {
            "name": "phyletic_expression",
            "display_name": "Expression",
            "type": "string",
            "required": True,
            "is_visible": True,
            "site_set": False,
            "help": "",
        }
    )


def test_the_expression_is_its_own_class() -> None:
    assert parameter_class(_expression()) == "phyletic_expression"


def test_the_expression_is_no_text_query() -> None:
    bound = BoundValue(
        value=StringValue(value="pfal>=1T AND pfag+pfhb<=1T"), source="stated"
    )

    assert not text_query(_expression(), bound)


def test_the_expression_is_read_back_in_words() -> None:
    assert rules_of(_expression()).measurement == "expression_reading"
