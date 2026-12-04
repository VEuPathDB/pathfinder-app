from __future__ import annotations

from veupathdb.errors import ValidationError


def refusal_naming(param: str, value: str) -> ValidationError:
    detail = f"{param} has no entry {value!r}. Candidates: Plasmodium vivax P01."
    return ValidationError(
        title="Invalid parameter value",
        detail=detail,
        errors=[{"param": param, "detail": detail, "value": value, "candidates": []}],
    )
