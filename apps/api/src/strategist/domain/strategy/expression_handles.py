from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping

from pydantic import JsonValue
from veupathdb.domain.parameters import (
    PHYLETIC_EXPRESSION_PARAM,
    ParamValue,
    shown_stated,
    to_wire,
)

from strategist.domain.strategy.computed_groups import COMPARISON_PREFIX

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


def cut_stated(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return f"{text[:limit]} (cut from {len(text):,} characters)"


__all__ = [
    "cut_stated",
    "expression_handle",
    "handles_in",
    "is_handle",
    "shown_wire",
    "stated_value",
    "stated_values",
]
