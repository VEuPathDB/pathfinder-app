from __future__ import annotations

import hashlib
import re
from collections.abc import Iterable, Mapping

from pydantic import Field, JsonValue
from veupathdb.domain.parameters import (
    PHYLETIC_EXPRESSION_PARAM,
    ParamValue,
    shown_stated,
    to_wire,
)
from veupathdb.domain.strategy import StrategyStep
from veupathdb_mcp.catalog import ResolveContext

from strategist.domain.strategy.computed_groups import COMPARISON_PREFIX
from strategist.domain.strategy.session import StrategyGraph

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


def _held_expressions(steps: Iterable[StrategyStep]) -> dict[str, str]:
    return {
        expression_handle(wire): wire
        for step in steps
        if PHYLETIC_EXPRESSION_PARAM in step.parameters
        and (wire := to_wire(step.parameters[PHYLETIC_EXPRESSION_PARAM]))
    }


class UnheldHandleError(ValueError):
    def __init__(self, handle: str) -> None:
        super().__init__(
            f"{handle} names no phyletic expression this conversation wrote or "
            "its strategy holds. Write the pattern again and pass the handle "
            "that comes back."
        )


class StatedContext(ResolveContext):
    expressions: dict[str, str] = Field(default_factory=dict)

    @classmethod
    def of(
        cls,
        site_id: str,
        message: str,
        *,
        written: Mapping[str, str],
        graph: StrategyGraph | None,
    ) -> StatedContext:
        held = {} if graph is None else _held_expressions(graph.steps.values())
        return cls(site_id=site_id, message=message, expressions={**held, **written})

    def stated(self, values: Mapping[str, JsonValue]) -> dict[str, JsonValue]:
        return {name: self._read(name, value) for name, value in values.items()}

    def _read(self, name: str, value: JsonValue) -> JsonValue:
        match value:
            case str() if name == PHYLETIC_EXPRESSION_PARAM and is_handle(value):
                handle = value.strip()
                if handle not in self.expressions:
                    raise UnheldHandleError(handle)
                return self.expressions[handle]
            case _:
                return value


def cut_stated(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return f"{text[:limit]} (cut from {len(text):,} characters)"


__all__ = [
    "StatedContext",
    "UnheldHandleError",
    "cut_stated",
    "expression_handle",
    "handles_in",
    "is_handle",
    "shown_wire",
    "stated_value",
    "stated_values",
]
