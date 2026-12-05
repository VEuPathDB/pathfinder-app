from __future__ import annotations

from typing import Any, Final

from assistant_core.models.scripted import (
    called_tool_parts,
    current_scope_id,
    current_turn,
    scripted_call,
    scripted_text,
)
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    TextPart,
    ToolCallPart,
    UserPromptPart,
)

from strategist.ai.single.agent import ROWS_OWED
from strategist_scripted.models.site_values import SiteValues
from strategist_scripted.models.strategy_specs import TAXON

SINGLE_BUILD_ARC: Final = "single-build"
SINGLE_ROW_ARC: Final = "single-row"
SINGLE_REPLACE_ARC: Final = "single-replace"
REMEMBER_ARC: Final = "remember"
SINGLE_EXPORT_ARC: Final = "single-export"
EXPLORE_EXPORT_ARC: Final = "explore-export"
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
EXPORTED_REPLY: Final = "[mock] The file of the result is under this reply."
REMEMBERED_REPLY: Final = "[mock] The preference is kept for your later conversations."
ROW_REPLY: Final = "[mock] The row you picked was applied, as the facts show."
KEEP_ROW: Final = "Keep those of the same organism"
ADD_ROW: Final = "Add the genes of the same organism"
ROWS: Final = (KEEP_ROW, ADD_ROW)


def _organism() -> list[str]:
    return [SiteValues.for_site(current_scope_id.get()).organism]


def _offered(rows: list[dict[str, Any]]) -> ToolCallPart:
    return scripted_call("suggest_next_steps", {"rows": rows, "offer_finish": False})


def _taxon_row(label: str, operator: str) -> dict[str, Any]:
    return {
        "label": label,
        "kind": "add_step",
        "search_name": TAXON,
        "parameters": {"organism": _organism()},
        "operator": operator,
    }


def _rows() -> ToolCallPart:
    return _offered([_taxon_row(KEEP_ROW, "INTERSECT"), _taxon_row(ADD_ROW, "UNION")])


def _checked() -> ToolCallPart:
    return scripted_call("check_strategy", {"asked_values": []})


def _build() -> ToolCallPart:
    root: dict[str, Any] = {
        "searchName": TAXON,
        "parameters": {"organism": _organism()},
    }
    return scripted_call("build_strategy", {"root": root})


def _export() -> ToolCallPart:
    return scripted_call("export_result", {})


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


def _sent_back_for_rows(messages: list[ModelMessage]) -> bool:
    return any(
        isinstance(part, UserPromptPart) and ROWS_OWED in str(part.content)
        for message in current_turn(messages)
        if isinstance(message, ModelRequest)
        for part in message.parts
    )


def single_echo(messages: list[ModelMessage]) -> ToolCallPart | TextPart:
    offered = [_checked(), _rows()] if _sent_back_for_rows(messages) else [_checked()]
    return _played(offered, SINGLE_ECHO, messages)


def single_build(messages: list[ModelMessage]) -> ToolCallPart | TextPart:
    return _played([_build(), _rows(), _checked()], BUILT_REPLY, messages)


def single_row(messages: list[ModelMessage]) -> ToolCallPart | TextPart:
    return _played([_rows(), _checked()], ROW_REPLY, messages)


def single_replace(messages: list[ModelMessage]) -> ToolCallPart | TextPart:
    return _played([_build(), _rows(), _checked()], REPLACED_REPLY, messages)


def single_export(messages: list[ModelMessage]) -> ToolCallPart | TextPart:
    return _played([_build(), _export(), _rows(), _checked()], BUILT_REPLY, messages)


def explore_export(messages: list[ModelMessage]) -> ToolCallPart | TextPart:
    return _played([_export()], EXPORTED_REPLY, messages)


def single_remember(messages: list[ModelMessage]) -> ToolCallPart | TextPart:
    return _played([_remember(), _checked()], REMEMBERED_REPLY, messages)


def single_read_loop(messages: list[ModelMessage]) -> ToolCallPart:
    del messages
    return scripted_call(LOOPED_READ, {})
