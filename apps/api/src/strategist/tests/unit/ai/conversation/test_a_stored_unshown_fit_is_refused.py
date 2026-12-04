"""A stored column fit the site did not show, saved with no refusal status, is
refused when it loads, so its verdict never reads as a count of none and the
conversation still continues."""

from __future__ import annotations

from typing import Annotated, TypeAliasType, get_args, get_origin

import pytest
from pydantic import BaseModel, ValidationError, WrapValidator

from strategist.ai.graph.state import (
    PipelineState,
)
from strategist.domain.column_fit import UNREADABLE_COLUMN_FIT, ColumnFit
from strategist.tests._support.column_fits import tm_fit


def test_a_stored_fit_with_no_refusal_status_is_refused_by_type() -> None:
    stored = tm_fit(0, 0).model_dump(by_alias=True, mode="json")
    del stored["refusedStatus"]
    stored["shown"] = False

    with pytest.raises(ValidationError) as refused:
        ColumnFit.model_validate(stored)

    assert [e["type"] for e in refused.value.errors()] == [UNREADABLE_COLUMN_FIT]


def test_a_stored_refusal_reloads_with_its_status() -> None:
    fit = tm_fit(0, 0).model_copy(update={"refused_status": 400})

    back = ColumnFit.model_validate(fit.model_dump(by_alias=True, mode="json"))

    assert (back, back.fits) == (fit, "not_shown")


def _wraps(metadata: tuple[object, ...]) -> bool:
    return any(isinstance(m, WrapValidator) for m in metadata)


def _parts(annotation: object) -> tuple[tuple[object, ...], bool]:
    origin = get_origin(annotation)
    if isinstance(annotation, TypeAliasType):
        return (annotation.__value__,), False
    if isinstance(origin, TypeAliasType):
        value = origin.__value__
        wraps = get_origin(value) is Annotated and _wraps(get_args(value)[1:])
        return get_args(annotation), wraps
    if origin is Annotated:
        inner, *metadata = get_args(annotation)
        return (inner,), _wraps(tuple(metadata))
    return get_args(annotation), False


def _unwrapped(
    annotation: object, path: str, wrapped: bool, seen: tuple[type, ...]
) -> list[str]:
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        if annotation is ColumnFit:
            return [] if wrapped else [path]
        if annotation in seen:
            return []
        return [
            p
            for name, field in annotation.model_fields.items()
            for p in _unwrapped(
                field.annotation, f"{path}.{name}", wrapped, (*seen, annotation)
            )
        ]
    inner, wraps = _parts(annotation)
    return [p for a in inner for p in _unwrapped(a, path, wrapped or wraps, seen)]


def test_every_column_fit_a_conversation_keeps_is_refused_when_unreadable() -> None:
    assert _unwrapped(PipelineState, "PipelineState", False, ()) == []
