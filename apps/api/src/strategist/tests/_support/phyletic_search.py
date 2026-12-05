from __future__ import annotations

from veupathdb.domain.parameters import (
    PHYLETIC_EXPRESSION_PARAM,
    PHYLETIC_EXPRESSION_SEARCH,
)
from veupathdb.wdk import WDKSearch

PHYLETIC_SEARCH = WDKSearch.model_validate(
    {
        "urlSegment": PHYLETIC_EXPRESSION_SEARCH,
        "fullName": f"GroupQuestions.{PHYLETIC_EXPRESSION_SEARCH}",
        "displayName": "Phyletic pattern",
        "parameters": [
            {
                "name": PHYLETIC_EXPRESSION_PARAM,
                "type": "string",
                "displayName": "Expression",
                "isVisible": True,
                "isReadOnly": False,
                "allowEmptyValue": False,
                "dependentParams": [],
                "length": 4000,
            }
        ],
    }
)
