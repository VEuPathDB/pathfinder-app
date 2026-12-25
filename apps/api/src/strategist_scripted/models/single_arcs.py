from __future__ import annotations

from typing import Any, Final

from assistant_core.models.scripted import (
    current_scope_id,
    scripted_call,
    scripted_text,
)
from pydantic_ai.messages import (
    ModelMessage,
    TextPart,
    ToolCallPart,
)

from strategist_scripted.models.arc_args import SIGNALP_VERSIONS
from strategist_scripted.models.played import (
    FOLLOW_UP_QUESTION,
    played,
)
from strategist_scripted.models.reads import instructions_of
from strategist_scripted.models.site_values import SiteValues
from strategist_scripted.models.strategy_specs import SIGNAL_PEPTIDE, TAXON

SINGLE_BUILD_ARC: Final = "single-build"
SINGLE_SIGNAL_ARC: Final = "single-signal"
SINGLE_ROW_ARC: Final = "single-row"
SINGLE_REPLACE_ARC: Final = "single-replace"
REMEMBER_ARC: Final = "remember"
ASK_ACCOUNT_ARC: Final = "ask-account"
SINGLE_EXPORT_ARC: Final = "single-export"
EXPLORE_EXPORT_ARC: Final = "explore-export"
READ_LOOP_ARC: Final = "read-loop"
LOOPED_READ: Final = "list_columns"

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
ACCOUNT_READ_REPLY: Final = "[mock] Account access handled."
ROW_REPLY: Final = "[mock] The row you picked was applied, as the facts show."
PICKED_REPLY: Final = "[mock] The picked plan is built as pinned:"
OFF_TOPIC_PROSE: Final = (
    "Strategist builds and checks search strategies on the VEuPathDB "
    "sites, and runs EDA and exports on what they return. "
    "Ask me one of those and I will take it from there."
)
_PINNED_STRUCTURE: Final = "- structure: "
KEEP_ROW: Final = "Keep those of the same organism"
ADD_ROW: Final = "Add the genes of the same organism"
ROWS: Final = (KEEP_ROW, ADD_ROW)


def _organism() -> list[str]:
    return [SiteValues.for_site(current_scope_id.get()).organism]


def _offered(changes: list[dict[str, Any]]) -> ToolCallPart:
    return scripted_call(
        "suggest_next_steps",
        {"changes": changes, "questions": [FOLLOW_UP_QUESTION], "offer_finish": False},
    )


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


def _signal_build() -> ToolCallPart:
    root: dict[str, Any] = {
        "searchName": SIGNAL_PEPTIDE,
        "parameters": {
            "organism": _organism(),
            "signalp_version": SIGNALP_VERSIONS[0],
        },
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


def _ask_account() -> ToolCallPart:
    return scripted_call(
        "ask_to_read_the_account",
        {"what": "Read your saved strategies on PlasmoDB"},
    )


def single_echo(messages: list[ModelMessage]) -> ToolCallPart | TextPart:
    structure = _pinned_structure(messages)
    reply = SINGLE_ECHO if structure is None else f"{PICKED_REPLY} {structure}"
    return played([_checked()], reply, messages)


def _pinned_structure(messages: list[ModelMessage]) -> str | None:
    pinned = [
        line
        for line in instructions_of(messages).splitlines()
        if line.startswith(_PINNED_STRUCTURE)
    ]
    return pinned[-1] if pinned else None


def single_build(messages: list[ModelMessage]) -> ToolCallPart | TextPart:
    return played([_build(), _rows(), _checked()], BUILT_REPLY, messages)


def single_signal(messages: list[ModelMessage]) -> ToolCallPart | TextPart:
    return played([_signal_build(), _rows(), _checked()], BUILT_REPLY, messages)


def single_row(messages: list[ModelMessage]) -> ToolCallPart | TextPart:
    return played([_rows(), _checked()], ROW_REPLY, messages)


def single_replace(messages: list[ModelMessage]) -> ToolCallPart | TextPart:
    return played([_build(), _rows(), _checked()], REPLACED_REPLY, messages)


def single_export(messages: list[ModelMessage]) -> ToolCallPart | TextPart:
    return played([_build(), _export(), _rows(), _checked()], BUILT_REPLY, messages)


def explore_export(messages: list[ModelMessage]) -> ToolCallPart | TextPart:
    return played([_export(), _checked(), _offered([])], EXPORTED_REPLY, messages)


def off_topic_reply(messages: list[ModelMessage]) -> TextPart:
    del messages
    return scripted_text(OFF_TOPIC_PROSE)


def single_remember(messages: list[ModelMessage]) -> ToolCallPart | TextPart:
    return played([_remember(), _checked(), _offered([])], REMEMBERED_REPLY, messages)


def single_ask_account(messages: list[ModelMessage]) -> ToolCallPart | TextPart:
    return played(
        [_ask_account(), _checked(), _offered([])], ACCOUNT_READ_REPLY, messages
    )


def single_read_loop(messages: list[ModelMessage]) -> ToolCallPart:
    del messages
    return scripted_call(LOOPED_READ, {})
