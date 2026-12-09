"""Offline corpus auditing for trivial passes, duplicates, and scripted prompts."""

from __future__ import annotations

import re
from collections.abc import Sequence

from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict, Field

from strategist.evals.case import EvalCase
from strategist.evals.phrases import states_count
from strategist.evals.scoring import ObservedOutcome, score_case

_PRODUCT_TOOL = re.compile(
    r"\b(?:get_live_strategy_state|clear_strategy|search_for_searches|build_strategy)\b"
)
_QUOTED_COUNT_CUE = re.compile(
    r"\b(?:feels like|workable size|accept|ok|great|before i accept)\b",
    re.IGNORECASE,
)
_TWO_DIGIT_INT = re.compile(r"\b\d{2,}\b")


class CorpusTriageReport(CamelModel):
    """Offline quality audit over a directory of eval cases."""

    model_config = ConfigDict(frozen=True)

    total_cases: int
    passes_do_nothing: list[str] = Field(default_factory=list)
    duplicate_turn_groups: list[list[str]] = Field(default_factory=list)
    scripted_count_quotes: list[str] = Field(default_factory=list)
    product_tool_prompts: list[str] = Field(default_factory=list)
    missing_gold_readings: list[str] = Field(default_factory=list)
    by_site: dict[str, int] = Field(default_factory=dict)
    by_split: dict[str, int] = Field(default_factory=dict)
    by_task_type: dict[str, int] = Field(default_factory=dict)


_MULTI_TURN_MIN = 2
_MIN_QUOTED_COUNT = 10


def _has_scripted_count_quote(case: EvalCase) -> bool:
    if len(case.turns) < _MULTI_TURN_MIN:
        return False
    later = case.turns[1:]
    if case.expected.root_count is not None:
        recorded = case.expected.root_count.count
        if recorded >= _MIN_QUOTED_COUNT and any(
            states_count(turn, recorded) for turn in later
        ):
            return True
    return any(
        _QUOTED_COUNT_CUE.search(turn) is not None
        and _TWO_DIGIT_INT.search(turn) is not None
        for turn in later
    )


def triage_corpus(cases: Sequence[EvalCase]) -> CorpusTriageReport:
    """Audit cases offline without touching WDK or a model."""
    do_nothing = ObservedOutcome(built_strategy=False, reply_text="")
    passes_do_nothing: list[str] = []
    by_turns: dict[tuple[str, tuple[str, ...]], list[str]] = {}
    scripted_quotes: list[str] = []
    tool_prompts: list[str] = []
    missing_golds: list[str] = []
    by_site: dict[str, int] = {}
    by_split: dict[str, int] = {}
    by_task: dict[str, int] = {}

    for case in sorted(cases, key=lambda c: c.name):
        by_site[case.site_id] = by_site.get(case.site_id, 0) + 1
        by_split[case.split] = by_split.get(case.split, 0) + 1
        task_key = case.task_type or "unset"
        by_task[task_key] = by_task.get(task_key, 0) + 1

        if score_case(case, do_nothing).passed:
            passes_do_nothing.append(case.name)
        by_turns.setdefault((case.site_id, tuple(case.turns)), []).append(case.name)
        if _has_scripted_count_quote(case):
            scripted_quotes.append(case.name)
        if any(_PRODUCT_TOOL.search(turn) is not None for turn in case.turns):
            tool_prompts.append(case.name)
        if (
            case.expected.builds_strategy is not False
            and not case.expected.gold_readings
        ):
            missing_golds.append(case.name)

    duplicates = sorted(
        (sorted(names) for names in by_turns.values() if len(names) > 1),
        key=lambda group: group[0],
    )
    return CorpusTriageReport(
        total_cases=len(cases),
        passes_do_nothing=passes_do_nothing,
        duplicate_turn_groups=duplicates,
        scripted_count_quotes=scripted_quotes,
        product_tool_prompts=tool_prompts,
        missing_gold_readings=missing_golds,
        by_site=dict(sorted(by_site.items())),
        by_split=dict(sorted(by_split.items())),
        by_task_type=dict(sorted(by_task.items())),
    )


__all__ = ["CorpusTriageReport", "triage_corpus"]
