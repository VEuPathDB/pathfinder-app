from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping

from pydantic import JsonValue
from veupathdb.domain.parameters import (
    PHYLETIC_EXPRESSION_PARAM,
    ParamValue,
    PhyleticExpression,
    PhyleticTree,
    shown_stated,
    shown_stated_text,
    to_wire,
)

from strategist.domain.strategy.computed_groups import COMPARISON_PREFIX
from strategist.domain.strategy.expression_folds import condensed_reading

READING_LIMIT = 2_000
_DESCRIBED_LIMIT = 200
_PREFIX = "expr:"
_DIGITS = 12
_HANDLE = re.compile(rf"{_PREFIX}[0-9a-f]{{{_DIGITS}}}")
_NAMED = re.compile(rf"(?:{_PREFIX}|{COMPARISON_PREFIX})[0-9a-f]{{{_DIGITS}}}")


def expression_handle(expression: str) -> str:
    digest = hashlib.sha256(expression.encode()).hexdigest()
    return f"{_PREFIX}{digest[:_DIGITS]}"


def is_handle(text: str) -> bool:
    return _HANDLE.fullmatch(text.strip()) is not None


def handles_in(text: str) -> set[str]:
    return set(_NAMED.findall(text))


def shown_wire(name: str, wire: str) -> str:
    if name == PHYLETIC_EXPRESSION_PARAM and wire and not is_handle(wire):
        return expression_handle(wire)
    return wire


def _handle(name: str, value: ParamValue) -> str | None:
    wire = to_wire(value)
    if name == PHYLETIC_EXPRESSION_PARAM and wire:
        return shown_wire(name, wire)
    return None


def stated_value(name: str, value: ParamValue) -> JsonValue:
    handle = _handle(name, value)
    return shown_stated(value) if handle is None else handle


def stated_values(values: Mapping[str, ParamValue]) -> dict[str, JsonValue]:
    return {name: stated_value(name, value) for name, value in values.items()}


def stated_text(name: str, value: ParamValue) -> str:
    handle = _handle(name, value)
    return shown_stated_text(value) if handle is None else handle


def cut_stated(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return f"{text[:limit]} (cut from {len(text):,} characters)"


def expression_reading(text: str, tree: PhyleticTree) -> str:
    expression = PhyleticExpression.parse(text)
    described = expression.describe(tree)
    if len(described) <= _DESCRIBED_LIMIT:
        return described
    return condensed_reading(expression, len(text), tree, READING_LIMIT)


__all__ = [
    "READING_LIMIT",
    "cut_stated",
    "expression_handle",
    "expression_reading",
    "handles_in",
    "is_handle",
    "shown_wire",
    "stated_text",
    "stated_value",
    "stated_values",
]
