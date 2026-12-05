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
REMEMBER_ARC: Final = "remember"
READ_LOOP_ARC: Final = "read-loop"
LOOPED_READ: Final = "get_record_types"

SINGLE_ECHO: Final = "[mock] The single agent answers this message with no build."
BUILT_REPLY: Final = (
    "[mock] The strategy holds the organism's genes, as the counts beside this "
    "reply show."
)
REPLACED_REPLY: Final = (
    "[mock] The new strategy replaced the one the conversation held, as you approved."
)
REMEMBERED_REPLY: Final = "[mock] The preference is kept for your later conversations."
ROW_REPLY: Final = "[mock] The row you picked was applied, as the facts show."
KEEP_ROW: Final = "Keep those of the same organism"
EXPLAIN_ROW: Final = "Explain how the count was reached"
ROWS: Final = (KEEP_ROW, EXPLAIN_ROW)
ECHO_ROWS: Final = ("Name the organism to search", EXPLAIN_ROW)


def _organism() -> list[str]:
    return [SiteValues.for_site(current_scope_id.get()).organism]


def _offered(rows: list[dict[str, Any]]) -> ToolCallPart:
    return scripted_call("suggest_next_steps", {"rows": rows, "offer_finish": False})


def _rows() -> ToolCallPart:
    keep: dict[str, Any] = {
        "label": KEEP_ROW,
        "kind": "add_step",
        "search_name": TAXON,
        "parameters": {"organism": _organism()},
        "operator": "INTERSECT",
    }
    return _offered([keep, {"label": EXPLAIN_ROW, "kind": "other"}])


def _echo_rows() -> ToolCallPart:
    return _offered([{"label": label, "kind": "other"} for label in ECHO_ROWS])


def _checked() -> ToolCallPart:
    return scripted_call("check_strategy", {"asked_values": []})


def _build() -> ToolCallPart:
    root: dict[str, Any] = {
        "searchName": TAXON,
        "parameters": {"organism": _organism()},
    }
    return scripted_call("build_strategy", {"root": root})


def _remember() -> ToolCallPart:
    return scripted_call(
        "remember",
        {
            "kind": "preference",
            "name": "Default organism",
            "summary": "The researcher works with P. falciparum 3D7.",
            "content": {"organism": "Plasmodium falciparum 3D7"},
        },
    )


def _played(
    sequence: list[ToolCallPart], reply: str, messages: list[ModelMessage]
) -> ToolCallPart | TextPart:
    made = {call.tool_name for call in called_tool_parts(current_turn(messages))}
    unmade = [call for call in sequence if call.tool_name not in made]
    return unmade[0] if unmade else scripted_text(reply)


def single_echo(messages: list[ModelMessage]) -> ToolCallPart | TextPart:
    return _played([_echo_rows(), _checked()], SINGLE_ECHO, messages)


def single_build(messages: list[ModelMessage]) -> ToolCallPart | TextPart:
    return _played([_build(), _rows(), _checked()], BUILT_REPLY, messages)


def single_row(messages: list[ModelMessage]) -> ToolCallPart | TextPart:
    return _played([_rows(), _checked()], ROW_REPLY, messages)


def single_replace(messages: list[ModelMessage]) -> ToolCallPart | TextPart:
    return _played([_build(), _rows(), _checked()], REPLACED_REPLY, messages)


def single_remember(messages: list[ModelMessage]) -> ToolCallPart | TextPart:
    return _played([_remember(), _echo_rows(), _checked()], REMEMBERED_REPLY, messages)


def single_read_loop(messages: list[ModelMessage]) -> ToolCallPart:
    del messages
    return scripted_call(LOOPED_READ, {})
