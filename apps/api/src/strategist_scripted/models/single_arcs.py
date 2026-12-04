from __future__ import annotations

from typing import Any, Final

from assistant_core.models.scripted import (
    called_tool_parts,
    current_scope_id,
    current_turn,
    scripted_call,
    scripted_text,
)
from pydantic_ai.messages import ModelMessage, TextPart, ToolCallPart

from strategist_scripted.models.site_values import SiteValues
from strategist_scripted.models.strategy_specs import TAXON

SINGLE_BUILD_ARC: Final = "single-build"
SINGLE_ROW_ARC: Final = "single-row"
SINGLE_REPLACE_ARC: Final = "single-replace"

SINGLE_ECHO: Final = "[mock] The single agent answers this message with no build."
BUILT_REPLY: Final = (
    "[mock] The strategy holds the organism's genes, as the counts beside this "
    "reply show."
)
REPLACED_REPLY: Final = (
    "[mock] The new strategy replaced the one the conversation held, as you approved."
)
ROW_REPLY: Final = "[mock] The row you picked was applied, as the facts show."
KEEP_ROW: Final = "Keep those of the same organism"
ROWS: Final = (KEEP_ROW, "Explain how the count was reached")


def _organism() -> list[str]:
    return [SiteValues.for_site(current_scope_id.get()).organism]


def _rows() -> ToolCallPart:
    keep: dict[str, Any] = {
        "label": KEEP_ROW,
        "kind": "add_step",
        "search_name": TAXON,
        "parameters": {"organism": _organism()},
        "operator": "INTERSECT",
    }
    return scripted_call(
        "suggest_next_steps",
        {"rows": [keep, {"label": ROWS[1], "kind": "other"}], "offer_finish": False},
    )


def _build() -> ToolCallPart:
    root: dict[str, Any] = {
        "searchName": TAXON,
        "parameters": {"organism": _organism()},
    }
    return scripted_call("build_strategy", {"root": root})


def _played(
    sequence: list[ToolCallPart], reply: str, messages: list[ModelMessage]
) -> ToolCallPart | TextPart:
    made = {call.tool_name for call in called_tool_parts(current_turn(messages))}
    unmade = [call for call in sequence if call.tool_name not in made]
    return unmade[0] if unmade else scripted_text(reply)


def single_echo(messages: list[ModelMessage]) -> ToolCallPart | TextPart:
    return _played([_rows()], SINGLE_ECHO, messages)


def single_build(messages: list[ModelMessage]) -> ToolCallPart | TextPart:
    return _played([_build(), _rows()], BUILT_REPLY, messages)


def single_row(messages: list[ModelMessage]) -> ToolCallPart | TextPart:
    return _played([_rows()], ROW_REPLY, messages)


def single_replace(messages: list[ModelMessage]) -> ToolCallPart | TextPart:
    return _played([_build(), _rows()], REPLACED_REPLY, messages)
