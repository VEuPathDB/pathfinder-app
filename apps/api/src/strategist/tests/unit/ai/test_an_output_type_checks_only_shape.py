from __future__ import annotations

from typing import Annotated, TypeAliasType, get_args, get_origin

import annotated_types
from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    PlainValidator,
    WrapValidator,
)

from strategist.ai.graph.clipped_draft import clipped_draft
from strategist.domain import clipped
from strategist.domain.omitted_from_input import OmittedFromInput

_NORMALIZERS = {
    "_one_option_is_a_free_text_question",
    "_keys_on_the_readings_are_the_question_s",
    "_a_search_and_a_site_only_where_the_problem_takes_them",
    "_a_stored_other_dimension_is_untyped",
}
_LIMITS = (
    annotated_types.MaxLen,
    annotated_types.Ge,
    annotated_types.Gt,
    annotated_types.Le,
    annotated_types.Lt,
)
_FUNCTIONAL = (AfterValidator, BeforeValidator, PlainValidator, WrapValidator)


def _normalized_before(metadata: tuple[object, ...]) -> bool:
    return any(
        isinstance(m, BeforeValidator) and m.func is clipped_draft for m in metadata
    )


def _normalizes(
    validator: AfterValidator | BeforeValidator | PlainValidator | WrapValidator,
) -> bool:
    func = validator.func
    return func is clipped_draft or func.__module__ == clipped.__name__


def _rules(metadata: list[object]) -> list[str]:
    return [
        *(str(m) for m in metadata if isinstance(m, _LIMITS)),
        *(
            f"{type(m).__name__}({m.func.__qualname__})"
            for m in metadata
            if isinstance(m, _FUNCTIONAL) and not _normalizes(m)
        ),
    ]


def _walk(annotation: object, found: dict[type[BaseModel], list[str]]) -> None:
    if isinstance(annotation, TypeAliasType):
        _walk(annotation.__value__, found)
        return
    if get_origin(annotation) is Annotated:
        inner, *metadata = get_args(annotation)
        rules = _rules(metadata)
        if rules:
            found.setdefault(BaseModel, []).extend(rules)
        if not _normalized_before(tuple(metadata)):
            _walk(inner, found)
        return
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        if annotation in found:
            return
        decorators = annotation.__pydantic_decorators__
        found[annotation] = [
            *(n for n in decorators.model_validators if n not in _NORMALIZERS),
            *(n for n in decorators.field_validators if n not in _NORMALIZERS),
        ]
        for name, field in annotation.model_fields.items():
            if OmittedFromInput in field.metadata:
                continue
            found[annotation].extend(
                f"{name}: {rule}" for rule in _rules(field.metadata)
            )
            _walk(field.annotation, found)
        return
    for argument in get_args(annotation):
        _walk(argument, found)


def _judged(output: type[BaseModel]) -> dict[str, list[str]]:
    found: dict[type[BaseModel], list[str]] = {}
    _walk(output, found)
    return {model.__name__: rules for model, rules in found.items() if rules}


def _refuse_empty(value: str) -> str:
    if not value:
        raise ValueError(value)
    return value


class _Item(BaseModel):
    value: Annotated[str, AfterValidator(_refuse_empty)]


class _Judging(BaseModel):
    note: Annotated[str, clipped.text_clipped_to(10)]
    first: Annotated[str, BeforeValidator(_refuse_empty)]
    items: list[_Item]


def test_a_judgement_in_field_metadata_is_found_and_a_clip_is_not() -> None:
    assert _judged(_Judging) == {
        "_Judging": ["first: BeforeValidator(_refuse_empty)"],
        "_Item": ["value: AfterValidator(_refuse_empty)"],
    }
