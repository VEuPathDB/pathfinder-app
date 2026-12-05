from __future__ import annotations

import pytest
from pydantic import ValidationError
from pydantic_ai.tools import Tool

from strategist.ai.tools.standalone.catalog_discovery import get_parameter_options

_VALIDATE = Tool(get_parameter_options).function_schema.validator.validate_python


def _read(query: list[str]) -> dict[str, object]:
    return {"search_name": "GenesByTaxon", "parameter_id": "organism", "query": query}


def test_eight_phrasings_are_read() -> None:
    assert _VALIDATE(_read([f"name {n}" for n in range(8)]))["query"] == [
        f"name {n}" for n in range(8)
    ]


def test_more_phrasings_are_refused_at_the_call() -> None:
    with pytest.raises(ValidationError, match="at most 8 items"):
        _VALIDATE(_read([f"name {n}" for n in range(9)]))
