from __future__ import annotations

import re
from typing import Any, Final

from assistant_core.models.scripted import (
    current_scope_id,
    scripted_call,
    scripted_text,
)
from pydantic_ai.messages import ModelMessage, TextPart, ToolCallPart

from strategist_scripted.models.arc_args import SIGNALP_VERSIONS
from strategist_scripted.models.message_words import message
from strategist_scripted.models.played import asked_questions, played
from strategist_scripted.models.prose_arcs import OFF_TOPIC_PROSE
from strategist_scripted.models.site_values import SiteValues
from strategist_scripted.models.strategy_specs import GENE_TYPE, SIGNAL_PEPTIDE

EXPLORE_ARC: Final = "explore"
ONE_READING_ARC: Final = "explore-one-reading"
ONTO_ARC: Final = "explore-onto"
ONTO_LABEL: Final = "Signal peptides of the strategy"
ONTO_READING: Final = (
    "[mock] The site's signal peptide search narrows the strategy this conversation "
    "holds, and the row under this reply counts the genes both keep."
)
FIRST_LABEL = "Genes with a predicted signal peptide"
SECOND_LABEL = "Every protein-coding gene"
READINGS_REPLY = (
    "[mock] Two readings the site can build answer this question. The first "
    "reads the site's signal peptide search and the second its gene type "
    "search, and each row under this reply shows the genes the site counts for "
    "it. My hypothesis is that the first reading answers the question more "
    "closely, since the second holds every protein-coding gene."
)
NO_READING = (
    "[mock] The site holds no search that states this as asked, so I propose "
    "no reading. My hypothesis is that the literature names it under another "
    "term; switch to Build when you want a strategy."
)
ONE_READING = (
    "[mock] The site's signal peptide search states this as asked, and the "
    "facts beside this reply show the genes it counts."
)
_PREFERENCE = re.compile(r"\bprefer", re.IGNORECASE)


def _searches(organism: str) -> list[dict[str, Any]]:
    return [
        {
            "label": FIRST_LABEL,
            "search_name": SIGNAL_PEPTIDE,
            "parameters": {
                "organism": [organism],
                "signalp_version": SIGNALP_VERSIONS[0],
            },
        },
        {
            "label": SECOND_LABEL,
            "search_name": GENE_TYPE,
            "parameters": {
                "organism": [organism],
                "geneType": ["protein coding"],
                "includePseudogenes": "No",
            },
        },
    ]


def _readings(organism: str) -> dict[str, Any]:
    return {
        "readings": [
            {"title": search["label"], "searches": [search]}
            for search in _searches(organism)
        ]
    }


def _kept_preference() -> list[ToolCallPart]:
    stated = message()
    if _PREFERENCE.search(stated) is None:
        return []
    return [
        scripted_call(
            "remember",
            {
                "kind": "preference",
                "name": "stated preference",
                "summary": stated,
                "content": {"statement": stated},
            },
        )
    ]


def one_reading(messages: list[ModelMessage]) -> ToolCallPart | TextPart:
    organism = SiteValues.for_site(current_scope_id.get()).organism
    [first, _] = _readings(organism)["readings"]
    proposed = scripted_call("propose_readings", {"readings": [first]})
    return played([proposed, asked_questions()], ONE_READING, messages)


def explore_onto(messages: list[ModelMessage]) -> ToolCallPart | TextPart:
    organism = SiteValues.for_site(current_scope_id.get()).organism
    [peptide, _] = _searches(organism)
    reading = {"title": ONTO_LABEL, "searches": [peptide], "onto_strategy": "INTERSECT"}
    proposed = scripted_call("propose_readings", {"readings": [reading]})
    return played([proposed, asked_questions()], ONTO_READING, messages)


def explore_readings(messages: list[ModelMessage]) -> ToolCallPart | TextPart:
    organism = SiteValues.for_site(current_scope_id.get()).organism
    sequence = [
        scripted_call("propose_readings", _readings(organism)),
        *_kept_preference(),
        asked_questions(),
    ]
    return played(sequence, READINGS_REPLY, messages)


def off_topic_reply(messages: list[ModelMessage]) -> TextPart:
    del messages
    return scripted_text(OFF_TOPIC_PROSE)


def no_reading(messages: list[ModelMessage]) -> ToolCallPart | TextPart:
    return played([asked_questions()], NO_READING, messages)
