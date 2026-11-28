from __future__ import annotations

from veupathdb_mcp.catalog import DecisionRequest, DecisionResponse


async def no_decision(request: DecisionRequest) -> DecisionResponse | None:
    del request
    return None


async def every_entry(request: DecisionRequest) -> DecisionResponse | None:
    return DecisionResponse.model_validate(
        {
            "answers": [
                {
                    "type": "choice",
                    "name": question.name,
                    "choice": "all",
                    "probabilities": [{"value": "all", "probability": 1.0}],
                    "confidence": 1.0,
                }
                for question in request.questions
            ]
        }
    )
